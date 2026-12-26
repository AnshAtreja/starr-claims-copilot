"""The push_decision job: deliver one officer decision to the insurer's core system.

The queue delivers at least once and the core keeps one submission per request id, so the core
ends up with the decision exactly once, whatever fails in between.
"""

from dataclasses import dataclass
from uuid import UUID

import structlog

from claims_core.ports import DecisionLedger
from claims_infra.db.audit import append_event
from claims_infra.db.decisions_repo import SYNC, mark_delivered, mark_waiting, undelivered
from claims_infra.db.pool import Pool
from claims_infra.errors import CoreError
from claims_infra.queue import Job
from claims_worker.jobs import Failure

log = structlog.get_logger()


@dataclass(frozen=True)
class SyncContext:
    pool: Pool
    core: DecisionLedger


async def push_decision(job: Job, ctx: SyncContext) -> None:
    decision_id = UUID(job.payload["decision_id"])
    async with ctx.pool.connection() as conn:
        submission = await undelivered(conn, decision_id)
    if submission is None:
        return
    try:
        receipt = await ctx.core.submit(submission)
    except CoreError as exc:
        async with ctx.pool.connection() as conn:
            await mark_waiting(conn, decision_id, str(exc))
        raise
    async with ctx.pool.connection() as conn:
        await mark_delivered(conn, decision_id, receipt)


async def push_given_up(job: Job, failure: Failure, ctx: SyncContext) -> None:
    """The core refused the decision, or did not answer for a day. The decision stands and the
    claim still shows as not synced; after a fix, `make reconcile` sends it again."""
    log.error("decision_not_delivered")
    async with ctx.pool.connection() as conn, conn.transaction():
        await append_event(
            conn, actor=SYNC, event_type="core_push_failed",
            claim_id=UUID(job.payload["claim_id"]),
            payload={"decision_id": job.payload["decision_id"], "error": failure.error,
                     "attempts": job.attempts},
        )  # fmt: skip
