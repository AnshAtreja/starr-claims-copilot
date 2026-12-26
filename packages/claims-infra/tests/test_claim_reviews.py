"""What officers do with a claim before and besides deciding it: open it, find it, retry it."""

import asyncio
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from claims_core.contract import Decision
from claims_core.decision import Outcome
from claims_core.review import Kind, Role
from claims_core.unanswered import NO_ANSWER
from claims_infra.db.audit import claim_events, verify_chain
from claims_infra.db.claims_repo import (
    NewClaim,
    create_claim,
    get_claim,
    open_claim,
    save_outcome,
    set_status,
)
from claims_infra.db.decisions_repo import NewDecision, lock_claim, record_decision
from claims_infra.db.drafts_repo import lock_draft
from claims_infra.db.metrics_view import measure
from claims_infra.db.next_claim import open_next
from claims_infra.db.queue_view import QueueFilter, View, count_claims, list_claims
from claims_infra.db.read_again import BadFile, fail_claim, read_again, retry_claim
from claims_infra.db.users_repo import User, add_user, find_user
from claims_infra.errors import FileProblem, NotDecidableError, NotFailedError, NotWaitingError
from claims_infra.queue import JobQueue
from claims_infra.rulesets import load_rulebook

BOOK = load_rulebook(Path(__file__).resolve().parents[3] / "rulesets")


async def person(conn: Any, name: str) -> User:
    await add_user(conn, name, name.title(), Role.OFFICER, "a long password", actor="test")
    found = await find_user(conn, name)
    assert found is not None
    return found[0]


async def received(conn: Any, external_id: str) -> UUID:
    claim_id, _ = await create_claim(
        conn, NewClaim(external_id, "STH1", "seed", None, str(uuid4()), [])
    )
    return claim_id


async def drafted(conn: Any, external_id: str, decision: Decision = Decision.PARTIAL,
                  payable: int = 83767, facts: dict[str, Any] | None = None) -> UUID:  # fmt: skip
    claim_id = await received(conn, external_id)
    await drafted_as(conn, claim_id, decision, payable, facts)
    return claim_id


async def drafted_as(
    conn: Any, claim_id: UUID, decision: Decision = Decision.PARTIAL, payable: int = 83767,
    facts: dict[str, Any] | None = None,
) -> None:  # fmt: skip
    outcome = Outcome(decision, Decimal(payable), ("Payable as per policy",), ())
    result = {"decision": decision.value, "payable_amount": payable, "fraud_flags": []}
    await save_outcome(conn, claim_id, facts=facts or {"fields": {}}, result=result, draft=outcome,
                       adjudication_id=None, network=(None, None))  # fmt: skip


async def opened(conn: Any, claim_id: UUID, user: User) -> None:
    await open_claim(conn, claim_id, user_id=user.id, actor=user.actor)


def test_opening_a_waiting_claim_puts_it_in_review_with_the_first_officer(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asha, kiran = await person(conn, "asha"), await person(conn, "kiran")
            claim_id = await drafted(conn, "CLM-T1")
            for user in (asha, asha, kiran):
                await opened(conn, claim_id, user)
            (row,), _ = await list_claims(conn, QueueFilter(), limit=9, offset=0)
            assert (row.status, row.reviewer) == ("in_review", "Asha")
            events = [(e.event_type, e.actor) for e in await claim_events(conn, claim_id)]
            assert events == [
                ("review_started", "Asha"), ("draft_decision", "system:worker"),
                ("claim_received", "system:seed"),
            ]  # fmt: skip

    asyncio.run(scenario())


async def looks(conn: Any) -> list[tuple[str, str]]:
    cursor = await conn.execute(
        "select u.name, c.external_id from access_log a join users u on u.id = a.user_id"
        " join claims c on c.id = a.claim_id where a.event = 'claim_opened' order by a.id"
    )
    return [(row["name"], row["external_id"]) for row in await cursor.fetchall()]


def test_who_has_seen_a_claim_can_be_said_afterwards(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asha, kiran = await person(conn, "asha"), await person(conn, "kiran")
            first, second = await drafted(conn, "CLM-T1"), await drafted(conn, "CLM-T2")
            for claim_id, user in ((first, asha), (first, asha), (first, kiran), (second, asha)):
                await opened(conn, claim_id, user)
            seen = [("Asha", "CLM-T1"), ("Kiran", "CLM-T1"), ("Asha", "CLM-T2")]
            assert await looks(conn) == seen  # once each, although Asha looked twice
            await conn.execute("update access_log set at = at - interval '12 hours'")
            await opened(conn, first, asha)
            assert await looks(conn) == [*seen, ("Asha", "CLM-T1")]

    asyncio.run(scenario())


def test_opening_a_decided_claim_changes_nothing(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asha, claim_id = await person(conn, "asha"), await drafted(conn, "CLM-T1")
            await set_status(conn, claim_id, "synced")
            await opened(conn, claim_id, asha)
            claim = await get_claim(conn, claim_id)
            assert claim is not None
            assert claim.status == "synced"
            assert (await claim_events(conn, claim_id))[0].event_type == "draft_decision"
            assert await looks(conn) == [("Asha", "CLM-T1")]

    asyncio.run(scenario())


def test_the_next_claim_is_the_longest_wait_that_nobody_has_opened(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asha, kiran = await person(conn, "asha"), await person(conn, "kiran")
            await conn.commit()  # or every claim would have come at the same moment
            first = await drafted(conn, "CLM-T1")
            query = await drafted(conn, "CLM-T2", Decision.QUERY)
            last = await drafted(conn, "CLM-T3")
            await received(conn, "CLM-T4")  # has no draft yet
            anything, queries = QueueFilter(), QueueFilter(draft=Decision.QUERY)
            assert await open_next(conn, anything, asha) == first
            assert await open_next(conn, queries, kiran) == query
            assert await open_next(conn, queries, kiran) is None  # the others are no queries
            assert await open_next(conn, anything, kiran) == last
            assert await open_next(conn, anything, asha) is None
            rows, _ = await list_claims(conn, anything, limit=9, offset=0)
            assert [(row.status, row.reviewer) for row in rows] == [
                ("in_review", "Asha"), ("in_review", "Kiran"), ("in_review", "Kiran"),
            ]  # fmt: skip
            assert (await claim_events(conn, first))[0].event_type == "review_started"

    asyncio.run(scenario())


def test_officers_who_ask_at_the_same_moment_get_a_claim_each(db) -> None:
    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn:
                asha = await person(conn, "asha")
                await conn.commit()
                claims = [await drafted(conn, f"CLM-T{n}") for n in range(1, 5)]

            async def ask() -> UUID | None:
                async with pool.connection() as conn:
                    return await open_next(conn, QueueFilter(), asha)

            async with pool.connection() as conn, conn.transaction():
                await lock_claim(conn, claims[0])  # somebody else is being given this one
                async with asyncio.timeout(2):
                    assert await ask() == claims[1]
            given = await asyncio.gather(ask(), ask(), ask())
            assert sorted(filter(None, given), key=claims.index) == [
                claims[0], claims[2], claims[3],
            ]  # fmt: skip

    asyncio.run(scenario())


def test_the_queue_puts_the_longest_wait_first_and_each_claim_in_one_view(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            for name in ("CLM-T1", "CLM-T2"):
                await drafted(conn, name)
            failed, done = await received(conn, "CLM-T3"), await drafted(conn, "CLM-T4")
            await received(conn, "CLM-T5")
            await set_status(conn, failed, "failed", error="unreadable PDF")
            await record_decision(conn, NewDecision(
                done, (await person(conn, "asha")).actor, Decision.REJECT, Decimal(0),
                "Not covered", Kind.OVERRIDDEN,
            ))  # fmt: skip
            assert await count_claims(conn) == {
                View.OPEN: 2, View.PROCESSING: 2, View.DECIDED: 1, View.DELETED: 0,
            }  # fmt: skip
            seen = {}
            for view in View:
                rows, total = await list_claims(conn, QueueFilter(view), limit=9, offset=0)
                assert total == len(rows)
                seen[view] = [row.external_id for row in rows]
            assert seen == {
                View.OPEN: ["CLM-T1", "CLM-T2"],
                View.PROCESSING: ["CLM-T3", "CLM-T5"],  # the failed one needs somebody
                View.DECIDED: ["CLM-T4"],
                View.DELETED: [],
            }
            (decided,), _ = await list_claims(conn, QueueFilter(View.DECIDED), limit=9, offset=0)
            assert (decided.decision, decided.decided_by) == (Decision.REJECT, "Asha")

    asyncio.run(scenario())


def test_a_claim_that_failed_leaves_the_queue_once_it_was_sent_again(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            failed = await received(conn, "CLM-T1")
            await fail_claim(conn, failed, error="unreadable PDF")
            await conn.commit()

            async def being_read() -> tuple[list[UUID], int]:
                rows, total = await list_claims(
                    conn, QueueFilter(View.PROCESSING), limit=9, offset=0
                )
                assert (await count_claims(conn))[View.PROCESSING] == total
                return [row.id for row in rows], total

            assert await being_read() == ([failed], 1)
            better = await received(conn, "CLM-T1")
            assert await being_read() == ([better], 1)

    asyncio.run(scenario())


def test_the_queue_is_searched_filtered_and_cut_into_pages(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            for n in range(1, 6):
                await drafted(conn, f"CLM-T{n}", Decision.QUERY if n % 2 else Decision.APPROVE)

            async def found(wanted: QueueFilter, offset: int = 0) -> tuple[list[str], int]:
                rows, total = await list_claims(conn, wanted, limit=2, offset=offset)
                return [row.external_id for row in rows], total

            assert await found(QueueFilter(), offset=2) == (["CLM-T3", "CLM-T4"], 5)
            assert await found(QueueFilter(search="clm-t4 ")) == (["CLM-T4"], 1)
            assert await found(QueueFilter(search="%")) == ([], 0)  # not a wildcard
            assert await found(QueueFilter(draft=Decision.QUERY)) == (["CLM-T1", "CLM-T3"], 3)
            assert await found(QueueFilter(flagged=True)) == ([], 0)

    asyncio.run(scenario())


def test_decided_claims_are_listed_once_with_their_last_decision_the_latest_first(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            asha = (await person(conn, "asha")).actor

            async def decide(claim_id: UUID, payable: int, days_ago: int) -> None:
                made = await record_decision(conn, NewDecision(
                    claim_id, asha, Decision.PARTIAL, Decimal(payable), "r", Kind.OVERRIDDEN,
                ))  # fmt: skip
                await conn.execute(
                    "update decisions set decided_at = now() - make_interval(days => %s)"
                    " where id = %s", (days_ago, made),
                )  # fmt: skip

            first, second = await drafted(conn, "CLM-T1"), await drafted(conn, "CLM-T2")
            copy = await drafted(conn, "CLM-T2")  # sent again: the core knows the two as one claim
            await decide(first, 100, days_ago=9)
            await decide(second, 200, days_ago=8)
            await decide(copy, 300, days_ago=7)  # replaces the decision on the claim it copies
            await decide(first, 400, days_ago=6)  # a change of mind

            async def found(wanted: QueueFilter, offset: int = 0) -> tuple[list[Any], int]:
                rows, total = await list_claims(conn, wanted, limit=2, offset=offset)
                return [(row.id, row.payable) for row in rows], total

            decided = QueueFilter(View.DECIDED)
            assert await found(decided) == ([(first, 400), (copy, 300)], 3)
            assert await found(decided, offset=2) == ([(second, 200)], 3)
            assert await found(decided, offset=4) == ([], 3)
            assert await found(QueueFilter(View.DECIDED, search="t2")) == (
                [(copy, 300), (second, 200)], 2,
            )  # fmt: skip

    asyncio.run(scenario())


def test_old_decisions_are_not_read_to_show_a_page_or_a_week(db) -> None:
    """Counted in rows and not in time, which depends on the computer."""

    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            await conn.execute(
                "with made as ("
                " insert into claims (id, external_id, policy_number, source, idempotency_key,"
                "                     status, created_at)"
                " select gen_random_uuid(), 'CLM-' || n, 'STH1', 'seed', n, 'synced',"
                "        now() - n * interval '1 hour' from generate_series(1, 4000) n returning *)"
                " insert into decisions (id, claim_id, external_id, actor, decision, payable,"
                "                        reason, kind, decided_at)"
                " select gen_random_uuid(), id, external_id, 'user:x', 'approve', 100, 'r',"
                "        'accepted', created_at from made"
            )
            await conn.execute("analyze claims, decisions")
            await conn.commit()

            async def rows_read() -> int:
                """Of the decisions, by this transaction so far."""
                cursor = await conn.execute(
                    "select seq_tup_read + idx_tup_fetch as rows from pg_stat_xact_user_tables"
                    " where relname = 'decisions'"
                )
                row = await cursor.fetchone()
                assert row is not None
                return int(row["rows"])

            rows, total = await list_claims(conn, QueueFilter(View.DECIDED), limit=50, offset=0)
            assert ([row.external_id for row in rows], total) == (
                [f"CLM-{n}" for n in range(1, 51)], 4000,
            )  # fmt: skip
            for_a_page = await rows_read()
            assert for_a_page < 1000
            found = await measure(
                conn, actor="user:x", days=7, target_days=4, usd_inr_rate=Decimal(88)
            )
            assert 6 * 24 <= found.received == found.decided <= 7 * 24  # one an hour
            # Postgres may read a table as small as this one whole, but not once for every day.
            assert await rows_read() - for_a_page < 3 * 4000

    asyncio.run(scenario())


def test_a_failed_claim_can_be_processed_again_and_only_a_failed_one(db) -> None:
    async def scenario() -> None:
        async with db() as pool:
            queue = JobQueue(pool, ["process_claim"], owner="test")
            async with pool.connection() as conn:
                claim_id = await received(conn, "CLM-T1")
                job = await queue.lease()
                assert job is not None
                with pytest.raises(NotFailedError):
                    await retry_claim(conn, claim_id, actor="user:asha")
                await queue.fail(job, "unreadable PDF", retryable=False)
                bad_file = BadFile("bill.pdf", FileProblem.DAMAGED)
                await fail_claim(conn, claim_id, error="unreadable PDF", bad_file=bad_file)
                claim = await get_claim(conn, claim_id)
                assert claim is not None
                assert (claim.status, claim.error) == ("failed", "unreadable PDF")
                await retry_claim(conn, claim_id, actor="user:asha")
                claim = await get_claim(conn, claim_id)
                assert claim is not None
                assert (claim.status, claim.error) == ("received", None)
                (row,) = await (await conn.execute("select bad_file from claims")).fetchall()
                assert row["bad_file"] is None
                again, failed = (await claim_events(conn, claim_id))[:2]
                assert (failed.event_type, failed.payload["problem"]) == (
                    "processing_failed", "damaged",
                )  # fmt: skip
                assert again.event_type == "retry_requested"
            again = await queue.lease()
            assert again is not None
            assert (again.id, again.attempts) == (job.id, 1)

    asyncio.run(scenario())


def test_a_claim_is_read_again_only_where_a_model_was_missing(db) -> None:
    """The type and the reading of the other pages stay, so they are neither read nor paid again."""

    async def scenario() -> None:
        async with db() as pool:
            queue = JobQueue(pool, ["process_claim"], owner="test")
            async with pool.connection() as conn:
                claim_id = await received(conn, "CLM-T1")
                job = await queue.lease()
                assert job is not None
                for n, (sorted_by, note) in enumerate(
                    (("rules", "n"), ("rules", NO_ANSWER), ("guess", NO_ANSWER))
                ):
                    await conn.execute(
                        "with file as (insert into claim_files (id, claim_id, position, name)"
                        " values (gen_random_uuid(), %(claim)s, %(n)s, 'f') returning id)"
                        " insert into pages (id, claim_id, file_id, page_index, page_key,"
                        " image_key, width, height, sha256, doc_type, classified_by, read_by,"
                        " notes) select gen_random_uuid(), %(claim)s, id, 0, %(n)s, 'i', 1, 1,"
                        " 'x', 'bill', %(by)s, 'ocr', %(notes)s from file",
                        {"claim": claim_id, "n": n, "by": sorted_by, "notes": [f"because {note}"]},
                    )
                with pytest.raises(NotWaitingError):  # the worker has it
                    await read_again(conn, claim_id, actor="user:asha")
                await drafted_as(conn, claim_id)
                with pytest.raises(NotWaitingError):  # it is still on its last steps
                    await read_again(conn, claim_id, actor="user:asha")
                await queue.complete(job)
                await conn.commit()
                other = await received(conn, "CLM-T2")

                await read_again(conn, claim_id, actor="user:asha")
                claim = await get_claim(conn, claim_id)
                assert claim is not None
                assert (claim.status, claim.result) == ("received", None)
                pages = await (await conn.execute(
                    "select doc_type, classified_by, read_by from pages order by page_key"
                )).fetchall()  # fmt: skip
                assert [tuple(page.values()) for page in pages] == [
                    ("bill", "rules", "ocr"), ("bill", "rules", None), (None, None, None),
                ]  # fmt: skip
                assert (await claim_events(conn, claim_id))[0].event_type == "retry_requested"
            leased = [await queue.lease(), await queue.lease()]
            assert [job.payload["claim_id"] for job in leased if job] == [str(claim_id), str(other)]

    asyncio.run(scenario())


def test_a_claim_no_ruleset_fits_can_still_be_decided(db) -> None:
    """The plan was not readable, so nothing was priced: the bill's total is all there is."""

    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            total = {"fields": {"total_billed": {"value": "5500.00"}}}
            priced = await drafted(conn, "CLM-T1", Decision.QUERY, 0, total)
            unread = await drafted(conn, "CLM-T2", Decision.QUERY, 0)
            async with conn.transaction():
                draft, current = await lock_draft(conn, priced, BOOK)
                assert (draft.billed, draft.approve_min_percent) == (Decimal(5500), 100)
                assert (draft.unread, current) == (False, None)
                draft, _ = await lock_draft(conn, unread, BOOK)
                assert (draft.billed, draft.unread) == (0, True)
                with pytest.raises(NotDecidableError):
                    await lock_draft(conn, uuid4(), BOOK)

    asyncio.run(scenario())


def test_a_decision_waits_for_another_officers_to_finish(db) -> None:
    """Both saw an undecided claim. The second must find the first one's decision, not miss it."""

    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn:
                claim_id = await drafted(conn, "CLM-T1")
            first_has_it = asyncio.Event()

            async def first() -> UUID:
                async with pool.connection() as conn, conn.transaction():
                    await lock_draft(conn, claim_id, BOOK)
                    first_has_it.set()
                    await asyncio.sleep(0.1)
                    return await record_decision(conn, NewDecision(
                        claim_id, "user:asha", Decision.PARTIAL, Decimal(83767), "As drafted",
                        Kind.ACCEPTED,
                    ))  # fmt: skip

            async def second() -> UUID | None:
                await first_has_it.wait()
                async with pool.connection() as conn, conn.transaction():
                    _, current = await lock_draft(conn, claim_id, BOOK)
                    return current.id if current else None

            made, seen = await asyncio.gather(first(), second())
            assert made == seen

    asyncio.run(scenario())


def test_a_claim_can_be_opened_while_somebody_decides_it(db) -> None:
    """The audit log takes one event at a time. If an event about a claim had to wait for the one
    who holds the claim, and they for the log, each would wait for the other."""

    async def scenario() -> None:
        async with db() as pool, pool.connection() as deciding, pool.connection() as opening:
            asha, kiran = await person(deciding, "asha"), await person(deciding, "kiran")
            claim_id = await drafted(deciding, "CLM-T1")
            await opened(deciding, claim_id, asha)
            await deciding.commit()
            async with deciding.transaction():
                await lock_draft(deciding, claim_id, BOOK)
                async with asyncio.timeout(2):
                    await opened(opening, claim_id, kiran)

    asyncio.run(scenario())


def test_an_event_that_was_changed_shows_it(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim_id = await drafted(conn, "CLM-T1")
            assert all(event.intact for event in await claim_events(conn, claim_id))
            await conn.execute("alter table audit_events disable trigger audit_events_no_update")
            await conn.execute(
                "update audit_events set payload = jsonb_set(payload, '{payable_amount}', '99999')"
                " where event_type = 'draft_decision'"
            )
            await conn.execute("alter table audit_events enable trigger audit_events_no_update")
            assert [e.intact for e in await claim_events(conn, claim_id)] == [False, True]
            assert await verify_chain(conn) is not None

    asyncio.run(scenario())
