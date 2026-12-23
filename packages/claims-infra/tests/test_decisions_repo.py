"""An officer's decision, its delivery job, the claim's status and the audit event: all or none."""

import asyncio
from dataclasses import replace
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from claims_core.contract import Decision
from claims_core.review import Kind
from claims_core.submission import Receipt, Submission
from claims_infra.db import decisions_repo
from claims_infra.db.audit import verify_chain
from claims_infra.db.claims_repo import NewClaim, create_claim, get_claim, set_status
from claims_infra.db.decisions_repo import (
    NewDecision,
    mark_delivered,
    mark_waiting,
    record_decision,
    send_again,
    sent_decisions,
    undelivered,
)
from claims_infra.errors import NotDecidableError
from claims_infra.queue import JobQueue


async def ready_claim(conn: Any, external_id: str = "CLM-T1", key: str = "k1") -> UUID:
    claim_id, _ = await create_claim(conn, NewClaim(external_id, "STH1", "seed", None, key, []))
    await set_status(conn, claim_id, "ready")
    return claim_id


def decision(claim_id: UUID, **changes: Any) -> NewDecision:
    made = NewDecision(claim_id, "user:asha", Decision.PARTIAL, Decimal(83767),
                       "Room rent limit (clause 4.1)", Kind.ACCEPTED)  # fmt: skip
    return replace(made, **changes)


async def rows(conn: Any, query: str) -> list[dict[str, Any]]:
    return await (await conn.execute(query)).fetchall()


async def status(conn: Any, claim_id: UUID) -> str:
    claim = await get_claim(conn, claim_id)
    assert claim is not None
    return claim.status


def test_a_decision_is_saved_with_its_job_status_and_audit_event(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim_id = await ready_claim(conn)
            made = await record_decision(conn, decision(claim_id))
            assert await status(conn, claim_id) == "decided"
            (job,) = await rows(conn, "select * from jobs where kind = 'push_decision'")
            assert job["payload"] == {"claim_id": str(claim_id), "decision_id": str(made)}
            assert job["max_attempts"] == 300
            (event,) = await rows(conn, "select * from audit_events where event_type = 'decided'")
            assert event["actor"] == "user:asha"
            assert (event["payload"]["decision"], event["payload"]["payable"]) == (
                "partial", "83767",
            )  # fmt: skip
            assert await verify_chain(conn) is None
            assert await undelivered(conn, made) == Submission(
                "CLM-T1", Decision.PARTIAL, Decimal(83767), "Room rent limit (clause 4.1)",
                request_id=str(made),
            )  # fmt: skip

    asyncio.run(scenario())


def test_if_any_part_fails_nothing_is_saved(db, monkeypatch: pytest.MonkeyPatch) -> None:
    async def fails(*args: Any, **kwargs: Any) -> str:
        raise ConnectionResetError

    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim_id = await ready_claim(conn)
            monkeypatch.setattr(decisions_repo, "append_event", fails)
            with pytest.raises(ConnectionResetError):
                await record_decision(conn, decision(claim_id))
            assert await status(conn, claim_id) == "ready"
            assert await rows(conn, "select 1 from decisions") == []
            assert await rows(conn, "select 1 from jobs where kind = 'push_decision'") == []

    asyncio.run(scenario())


@pytest.mark.parametrize("state", ["received", "processing", "failed"])
def test_a_claim_without_a_draft_cannot_be_decided(db, state: str) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim_id = await ready_claim(conn)
            await set_status(conn, claim_id, state)
            for unknown_or_early in (claim_id, uuid4()):
                with pytest.raises(NotDecidableError):
                    await record_decision(conn, decision(unknown_or_early))
            assert await rows(conn, "select 1 from decisions") == []

    asyncio.run(scenario())


def test_a_later_decision_replaces_one_that_was_not_delivered(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim_id = await ready_claim(conn)
            first = await record_decision(conn, decision(claim_id))
            second = await record_decision(conn, decision(claim_id, payable=Decimal(90000)))
            assert await undelivered(conn, first) is None  # nobody sends the old one now
            assert await undelivered(conn, second) is not None

    asyncio.run(scenario())


def test_a_late_answer_about_an_old_decision_does_not_mark_the_new_one_synced(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim_id = await ready_claim(conn)
            first = await record_decision(conn, decision(claim_id))
            second = await record_decision(conn, decision(claim_id, payable=Decimal(90000)))
            await mark_delivered(conn, first, Receipt("R1", "RECEIVED"))
            await mark_waiting(conn, first, "late")
            assert await status(conn, claim_id) == "decided"
            await mark_waiting(conn, second, "SYSTEM_BUSY")
            assert await status(conn, claim_id) == "sync_retrying"
            await mark_delivered(conn, second, Receipt("R2", "RECEIVED"))
            assert await status(conn, claim_id) == "synced"

    asyncio.run(scenario())


def test_a_decision_replaced_while_it_was_compared_is_not_sent_again(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim_id = await ready_claim(conn)
            first = await record_decision(conn, decision(claim_id))
            await mark_delivered(conn, first, Receipt("R1", "RECEIVED"))
            second = await record_decision(conn, decision(claim_id, payable=Decimal(90000)))
            await mark_delivered(conn, second, Receipt("R2", "RECEIVED"))
            await send_again(conn, first, "the core has no decision for this claim")
            assert await status(conn, claim_id) == "synced"  # not "retrying" for ever
            (kept,) = await rows(conn, "select core_reference from decisions where superseded")
            assert kept["core_reference"] == "R1"

    asyncio.run(scenario())


def test_two_officers_deciding_at_once_leave_one_current_decision(db) -> None:
    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn:
                claim_id = await ready_claim(conn)

            async def decide(payable: int) -> UUID:
                async with pool.connection() as conn:
                    return await record_decision(conn, decision(claim_id, payable=Decimal(payable)))

            await asyncio.gather(decide(1), decide(2), decide(3))
            async with pool.connection() as conn:
                made = await rows(conn, "select superseded from decisions")
                assert sorted(row["superseded"] for row in made) == [False, True, True]
                assert await verify_chain(conn) is None

    asyncio.run(scenario())


def test_the_same_insurer_claim_received_twice_still_has_one_current_decision(db) -> None:
    """The core knows only the claim id, so the latest decision counts whichever copy it is on."""

    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            first = await record_decision(conn, decision(await ready_claim(conn)))
            resent = await ready_claim(conn, key="k2")
            await record_decision(conn, decision(resent, payable=Decimal(90000)))
            assert await undelivered(conn, first) is None

    asyncio.run(scenario())


def test_only_finished_deliveries_are_compared_and_a_missing_one_is_queued_again(db) -> None:
    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn:
                claim_id = await ready_claim(conn)
                made = await record_decision(conn, decision(claim_id))
                assert await sent_decisions(conn, days=1) == []  # its job has not run yet
            queue = JobQueue(pool, ["push_decision"], owner="test")
            job = await queue.lease()
            assert job is not None
            async with pool.connection() as conn:
                await mark_delivered(conn, made, Receipt("R1", "RECEIVED"))
            await queue.complete(job)
            async with pool.connection() as conn:
                (sent,) = await sent_decisions(conn, days=1)
                assert (sent.external_id, sent.core_reference) == ("CLM-T1", "R1")
                await send_again(conn, made, "the core lost it")
                assert await status(conn, claim_id) == "sync_retrying"
                again = await undelivered(conn, made)
                assert again is not None
                assert again.request_id == str(made)  # the same request, so never a second payment
                assert await sent_decisions(conn, days=1) == []
            assert await queue.lease() is not None

    asyncio.run(scenario())
