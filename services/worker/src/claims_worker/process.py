"""The process_claim job: intake, the pipeline with a checkpoint after every stage, the result."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx2
from psycopg_pool import AsyncConnectionPool

from claims_core.eval_result import eval_result
from claims_core.signals import flags
from claims_infra.db.audit import append_event
from claims_infra.db.claims_repo import get_claim, get_files, save_outcome, set_status
from claims_infra.db.codec import facts_to_json
from claims_infra.queue import Job
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage
from claims_worker.calls import ClaimCallSink, current_claim
from claims_worker.checkpoint import ClaimStore
from claims_worker.context import Deps
from claims_worker.intake import fetch_files
from claims_worker.pipeline import run_pipeline

FINISHED = {"ready", "in_review", "decided", "synced", "sync_retrying"}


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
    token = current_claim.set(claim_id)
    try:
        await _process(job, ctx, claim_id)
    finally:
        await _write_calls(ctx, claim_id)
        current_claim.reset(token)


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


async def mark_failed(job: Job, error: str, ctx: WorkerContext) -> None:
    """Dead-lettered: the claim shows `failed` and goes to an operator, with an audit event."""
    claim_id = UUID(str(job.payload["claim_id"]))
    async with ctx.pool.connection() as conn, conn.transaction():
        await set_status(conn, claim_id, "failed", error=error)
        await append_event(
            conn, actor="system:worker", event_type="processing_failed",
            payload={"error": error}, claim_id=claim_id,
        )  # fmt: skip


async def _write_calls(ctx: WorkerContext, claim_id: UUID) -> None:
    calls = ctx.sink.take(claim_id)
    if not calls:
        return
    async with ctx.pool.connection() as conn:
        for c in calls:
            await conn.execute(
                "insert into llm_calls (claim_id, task, model, region, prompt_version, outcome,"
                " cost_usd, latency_ms, detail) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (claim_id, c.task, c.model, c.region, c.prompt_version, c.outcome, c.cost_usd,
                 c.latency_ms, c.detail),
            )  # fmt: skip
