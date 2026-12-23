"""Officers' decisions reach the core exactly once, whatever fails on the way, and what the core
holds is checked afterwards. Real Postgres and SOAP client; the core is the mock."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from functools import partial
from typing import Any
from uuid import UUID

import pytest

from claims_core.contract import Decision
from claims_core.reconcile import Verdict
from claims_core.review import Kind
from claims_infra.db.claims_repo import NewClaim, create_claim, get_claim, set_status
from claims_infra.db.decisions_repo import PUSH_DECISION, NewDecision, record_decision
from claims_infra.db.pool import Pool
from claims_infra.errors import CoreUnavailableError
from claims_infra.queue import JobQueue, enqueue
from claims_worker import push
from claims_worker.jobs import serve
from claims_worker.push import SyncContext, push_decision, push_given_up
from claims_worker.reconcile import reconcile


class Office:
    """One claim ready for a decision, and a core sync worker that is stepped by hand."""

    def __init__(self, pool: Pool, mock_core: Any, claim_id: UUID) -> None:
        self.pool, self.core, self.claim_id = pool, mock_core, claim_id
        self.ctx = SyncContext(pool, mock_core.client)
        self.queue = JobQueue(pool, [PUSH_DECISION], owner="test", rng=lambda: 0.0)

    async def decide(self, payable: int = 83767) -> UUID:
        async with self.pool.connection() as conn:
            return await record_decision(conn, NewDecision(
                self.claim_id, "user:asha", Decision.PARTIAL, Decimal(payable), "As drafted",
                Kind.ACCEPTED,
            ))  # fmt: skip

    async def work(self) -> None:
        """Runs the queue until nothing is due, the way the core sync process does."""
        stop = asyncio.Event()
        serving = asyncio.create_task(serve(
            self.queue, partial(push_decision, ctx=self.ctx), partial(push_given_up, ctx=self.ctx),
            at_once=1, poll_s=0.01, stop=stop,
        ))  # fmt: skip
        while await self.rows("select 1 from jobs where kind = 'push_decision'"
                              " and status in ('queued', 'running')"):  # fmt: skip
            await asyncio.sleep(0.01)
        stop.set()
        await serving

    async def rows(self, query: str) -> list[dict[str, Any]]:
        async with self.pool.connection() as conn:
            return await (await conn.execute(query)).fetchall()

    async def claim(self) -> tuple[str, str | None]:
        async with self.pool.connection() as conn:
            row = await get_claim(conn, self.claim_id)
        assert row is not None
        return row.status, row.error

    async def events(self) -> list[str]:
        found = await self.rows("select event_type from audit_events order by id")
        return [event["event_type"] for event in found][1:]  # after claim_received

    def submitted(self) -> list[int]:
        return [int(made.amount) for made in self.core.system.submissions.get("CLM-T1", [])]


@pytest.fixture
def office(db, mock_core):
    @asynccontextmanager
    async def opened() -> AsyncIterator[Office]:
        async with db() as pool:
            async with pool.connection() as conn:
                new = NewClaim("CLM-T1", "STH2409318", "seed", None, "k1", [])
                claim_id, _ = await create_claim(conn, new)
                await set_status(conn, claim_id, "ready")
            yield Office(pool, mock_core, claim_id)

    return opened


def test_a_decision_reaches_the_core_and_the_claim_shows_it(office) -> None:
    async def scenario() -> None:
        async with office() as o:
            await o.decide()
            await o.work()
            assert await o.claim() == ("synced", None)
            assert await o.events() == ["decided", "core_confirmed"]
            (row,) = await o.rows("select core_reference, delivered_at from decisions")
            (made,) = o.core.system.submissions["CLM-T1"]
            assert row["core_reference"] == made.reference
            assert row["delivered_at"] is not None
            assert (made.decision, made.amount, made.remarks) == (
                "PARTIAL", Decimal(83767), "As drafted",
            )  # fmt: skip

    asyncio.run(scenario())


def test_an_outage_only_delays_a_decision(office) -> None:
    async def scenario() -> None:
        async with office() as o:
            o.core.wire.cut = True
            await o.decide()
            job = await o.queue.lease()
            assert job is not None
            with pytest.raises(CoreUnavailableError):
                await push_decision(job, o.ctx)
            await o.queue.fail(job, "down", retryable=True)
            status, error = await o.claim()
            assert status == "sync_retrying"
            assert "ConnectError" in (error or "")
            o.core.wire.cut = False
            o.core.now += 60
            await o.work()
            assert await o.claim() == ("synced", None)
            assert o.submitted() == [83767]

    asyncio.run(scenario())


def test_a_crash_after_the_core_took_the_decision_sends_it_once(office, monkeypatch) -> None:
    async def crash(*args: object) -> None:
        raise ConnectionResetError("the database went away")

    async def scenario() -> None:
        async with office() as o:
            await o.decide()
            with monkeypatch.context() as patched:
                patched.setattr(push, "mark_delivered", crash)
                job = await o.queue.lease()
                assert job is not None
                with pytest.raises(ConnectionResetError):
                    await push_decision(job, o.ctx)
                await o.queue.fail(job, "crashed", retryable=True)
            assert o.submitted() == [83767]
            await o.work()
            assert o.submitted() == [83767]  # the same request id: the core gave its first answer
            assert (await o.claim())[0] == "synced"

    asyncio.run(scenario())


def test_only_the_latest_of_two_waiting_decisions_is_sent(office) -> None:
    async def scenario() -> None:
        async with office() as o:
            await o.decide(83767)
            await o.decide(90000)
            await o.work()
            assert o.submitted() == [90000]
            await o.decide(85000)  # a change of mind after delivery is a new submission
            await o.work()
            assert o.submitted() == [90000, 85000]

    asyncio.run(scenario())


def test_a_refused_decision_is_given_up_at_once_and_audited(office) -> None:
    async def scenario() -> None:
        async with office() as o:
            await o.core.client.claim("CLM-T1")  # logged in, so the fault meets the submission
            o.core.system.next_faults.append("INVALID_REQUEST")
            await o.decide()
            await o.work()
            (job,) = await o.rows("select status, attempts from jobs where kind = 'push_decision'")
            assert job == {"status": "dead", "attempts": 1}
            assert await o.events() == ["decided", "core_push_failed"]
            status, error = await o.claim()
            assert status == "sync_retrying"
            assert "INVALID_REQUEST" in (error or "")

    asyncio.run(scenario())


def test_the_core_sync_leaves_claim_processing_jobs_alone(office) -> None:
    async def scenario() -> None:
        async with office() as o:
            async with o.pool.connection() as conn:
                await enqueue(conn, "process_claim", {"claim_id": "x"}, idempotency_key="other")
            await o.decide()
            await o.work()
            (job,) = await o.rows("select status from jobs where idempotency_key = 'other'")
            assert job["status"] == "queued"

    asyncio.run(scenario())


# --- Reconciliation ---


async def check(o: Office) -> list[tuple[Verdict, str]]:
    found = await reconcile(o.pool, o.core.client, days=1)
    return [(comparison.verdict, comparison.detail) for _, comparison in found]


def test_a_core_that_agrees_needs_nothing(office) -> None:
    async def scenario() -> None:
        async with office() as o:
            await o.decide()
            assert await check(o) == []  # not sent yet: nothing to compare
            await o.work()
            assert await check(o) == [(Verdict.SAME, "")]
            assert await o.events() == ["decided", "core_confirmed"]

    asyncio.run(scenario())


def test_a_decision_the_core_lost_is_sent_again(office) -> None:
    async def scenario() -> None:
        async with office() as o:
            await o.decide()
            await o.work()
            o.core.system.submissions.clear()  # the core was restored from last night's backup
            o.core.system.answered.clear()
            ((verdict, _),) = await check(o)
            assert verdict is Verdict.MISSING
            assert (await o.claim())[0] == "sync_retrying"
            await o.work()
            assert o.submitted() == [83767]
            assert (await o.claim())[0] == "synced"
            assert await check(o) == [(Verdict.SAME, "")]
            assert await o.events() == ["decided", "core_confirmed", "core_drift", "core_confirmed"]

    asyncio.run(scenario())


def test_a_change_of_mind_the_core_never_got_is_sent_again(office) -> None:
    async def scenario() -> None:
        async with office() as o:
            await o.decide(90000)
            await o.work()
            o.core.system.next_faults.append("INVALID_REQUEST")
            await o.decide(83767)
            await o.work()  # refused, so given up
            assert o.submitted() == [90000]
            ((verdict, _),) = await check(o)  # the core still has our first decision
            assert verdict is Verdict.MISSING
            await o.work()
            assert o.submitted() == [90000, 83767]
            assert await check(o) == [(Verdict.SAME, "")]

    asyncio.run(scenario())


def test_a_different_amount_in_the_core_is_reported_and_never_overwritten(office) -> None:
    async def scenario() -> None:
        async with office() as o:
            await o.decide()
            await o.work()
            (made,) = o.core.system.submissions["CLM-T1"]
            o.core.system.submissions["CLM-T1"].append(
                type(made)("TYPED-IN-BY-HAND", "PARTIAL", Decimal(90000), "")
            )
            ((verdict, detail),) = await check(o)
            assert verdict is Verdict.DIFFERENT
            assert "TYPED-IN-BY-HAND" in detail
            await o.work()
            assert o.submitted() == [83767, 90000]  # nothing sent on top of it
            assert (await o.events())[-1] == "core_drift"

    asyncio.run(scenario())
