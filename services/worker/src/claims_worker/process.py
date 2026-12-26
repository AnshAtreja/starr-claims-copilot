"""The process_claim job: intake, the pipeline with a checkpoint after every stage, the result."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx2
from psycopg_pool import AsyncConnectionPool

from claims_core.eval_result import eval_result
from claims_core.signals import flags
from claims_infra.db.claims_repo import get_claim, get_files, save_outcome, set_status
from claims_infra.db.codec import facts_to_json
from claims_infra.db.read_again import BadFile, fail_claim
from claims_infra.errors import FileError
from claims_infra.queue import Job
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage
from claims_worker.calls import ClaimCallSink, calls_filed
from claims_worker.checkpoint import ClaimStore
from claims_worker.context import Deps
from claims_worker.intake import fetch_files
from claims_worker.jobs import Failure
from claims_worker.pipeline import run_pipeline

FINISHED = {"ready", "in_review", "decided", "synced", "sync_retrying", "deleted"}


@dataclass(frozen=True)
class WorkerContext:
    pool: AsyncConnectionPool[Any]
    storage: LocalStorage
    client: httpx2.AsyncClient
    deps: Deps
    sink: ClaimCallSink
    settings: Settings


async def process_claim(job: Job, ctx: WorkerContext) -> None:
    claim_id = UUID(str(job.payload["claim_id"]))
    async with calls_filed(ctx.pool, ctx.sink, claim_id):
        await _process(job, ctx, claim_id)


async def _process(job: Job, ctx: WorkerContext, claim_id: UUID) -> None:
    async with ctx.pool.connection() as conn:
        claim = await get_claim(conn, claim_id)
        if claim is None or claim.status in FINISHED:
            return  # idempotent: a re-delivered job for a finished claim does nothing
        await set_status(conn, claim_id, "processing", stage="intake", progress=5)
        file_rows = await get_files(conn, claim_id)
    max_bytes = ctx.settings.claim_max_file_mb * 1024 * 1024
    files = await fetch_files(ctx.pool, ctx.storage, ctx.client, claim_id, max_bytes=max_bytes)
    file_ids = {f.name: row.id for f, row in zip(files, file_rows, strict=True)}
    store = ClaimStore(ctx.pool, ctx.storage, claim_id, attempt=job.attempts, file_ids=file_ids)
    run = await store.load(files, claim)
    await run_pipeline(run, ctx.deps, on_stage=store.on_stage)
    assert run.facts is not None, "the resolve stage always produces facts"
    assert run.outcome is not None, "the adjudicate stage always produces an outcome"
    result = eval_result(
        run.facts, decision=run.outcome.decision, payable=run.outcome.payable,
        flags=flags(run.signals), claim_type=run.outcome.claim_type,
    )  # fmt: skip
    facts = facts_to_json(run.facts, {key: str(page_id) for key, page_id in store.page_ids.items()})
    async with ctx.pool.connection() as conn:
        await save_outcome(
            conn, claim_id, facts=facts, result=result, draft=run.outcome,
            adjudication_id=store.adjudication_id, network=(run.network, run.network_from),
        )  # fmt: skip


async def mark_failed(job: Job, failure: Failure, ctx: WorkerContext) -> None:
    """Dead-lettered: the claim shows `failed`, with an audit event. When a file is to blame, its
    officer is told which, and can ask for another copy. Anything else is for an operator."""
    claim_id, exc = UUID(str(job.payload["claim_id"])), failure.exc
    bad_file = BadFile(exc.file, exc.problem) if isinstance(exc, FileError) else None
    async with ctx.pool.connection() as conn:
        await fail_claim(conn, claim_id, error=failure.error, bad_file=bad_file)
