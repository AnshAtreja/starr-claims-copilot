"""The worker process: leases jobs from Postgres and runs them, a few claims at a time.

Run with `python -m claims_worker`. SIGTERM finishes the claims in hand and stops taking new ones;
a claim cut off mid-way is picked up again when its lease expires.
"""

import asyncio
import os
import signal
import socket
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx2
import structlog

from claims_infra.adjudication.categoriser import LlmLineCategoriser
from claims_infra.adjudication.interpreter import LlmClauseInterpreter
from claims_infra.db.bills_repo import PostgresBillRegister
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import open_pool
from claims_infra.db.reply_cache import PostgresReplyCache
from claims_infra.documents.ocr import TesseractOcr
from claims_infra.errors import DocumentError, LlmConfigError, ResidencyError
from claims_infra.extraction.reader import LlmPageReader
from claims_infra.llm.factory import build_gateway
from claims_infra.logs import configure_logging
from claims_infra.queue import Job, JobQueue
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage
from claims_worker.calls import ClaimCallSink
from claims_worker.context import Deps
from claims_worker.process import WorkerContext, mark_failed, process_claim

log = structlog.get_logger()


async def run_worker(settings: Settings, stop: asyncio.Event) -> None:
    rulebook = load_rulebook(Path(settings.rulesets_dir))  # a bad ruleset stops the start-up
    versions = sorted(r.version for r in rulebook.rulesets)
    log.info("rulesets_loaded", versions=versions, terms=rulebook.terms.version)
    pool = await open_pool(settings.database_url, max_size=settings.worker_concurrency * 2 + 2)
    try:
        async with pool.connection() as conn:
            await migrate(conn)
        sink = ClaimCallSink()
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()  # prices in force at start-up
        gateway = build_gateway(settings, cache=PostgresReplyCache(pool), today=today, sink=sink)
        models = settings.extract_with_model  # the kill switch covers every model task
        deps = Deps(
            TesseractOcr(settings.ocr_languages),
            LlmPageReader(gateway) if models else None,
            rulebook,
            PostgresBillRegister(pool),
            categoriser=LlmLineCategoriser(gateway) if models else None,
            interpreter=LlmClauseInterpreter(gateway) if models else None,
            concurrency=settings.worker_page_concurrency,
        )
        queue = JobQueue(pool, owner=f"{socket.gethostname()}:{os.getpid()}")
        # trust_env=False: never send .netrc credentials or env proxies to a URL a request named
        timeout = httpx2.Timeout(30.0)
        async with httpx2.AsyncClient(timeout=timeout, trust_env=False) as client:
            storage = LocalStorage(Path(settings.storage_local_root))
            ctx = WorkerContext(pool, storage, client, deps, sink, settings)
            await _serve(queue, ctx, stop)
    finally:
        await pool.close()


async def _serve(queue: JobQueue, ctx: WorkerContext, stop: asyncio.Event) -> None:
    slots = asyncio.Semaphore(ctx.settings.worker_concurrency)
    log.info("worker_started", concurrency=ctx.settings.worker_concurrency)
    async with asyncio.TaskGroup() as group:
        while not stop.is_set():
            await slots.acquire()
            job = await queue.lease()
            if job is None:
                slots.release()
                with suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), ctx.settings.worker_poll_seconds)
                continue
            group.create_task(_run(job, queue, ctx, slots))


_NEVER_RETRY = (DocumentError, LlmConfigError, ResidencyError)  # the same input fails the same way


def is_retryable(exc: Exception) -> bool:
    if isinstance(exc, _NEVER_RETRY):
        return False
    return bool(getattr(exc, "retryable", True))


async def _run(job: Job, queue: JobQueue, ctx: WorkerContext, slots: asyncio.Semaphore) -> None:
    bound = log.bind(job_id=job.id, claim_id=job.payload.get("claim_id"), attempt=job.attempts)
    beat = asyncio.create_task(_heartbeat(queue, job))
    try:
        await process_claim(job, ctx)
        await queue.complete(job)
        bound.info("job_done")
    except Exception as exc:  # any failure is recorded on the job; the worker itself carries on
        error = f"{type(exc).__name__}: {exc}"[:500]
        retryable = is_retryable(exc)
        dead = await queue.fail(job, error, retryable=retryable)
        bound.warning("job_failed", error_type=type(exc).__name__, retryable=retryable, dead=dead)
        if dead:
            await mark_failed(ctx, UUID(str(job.payload["claim_id"])), error)
    finally:
        beat.cancel()
        slots.release()


async def _heartbeat(queue: JobQueue, job: Job) -> None:
    """Extends the lease a few times per lease period while the claim is being processed."""
    while True:
        await asyncio.sleep(queue.lease_s / 3)
        try:
            alive = await queue.extend(job)
        except Exception as exc:  # one missed beat is not fatal: the lease lasts three beats
            log.warning("heartbeat_failed", job_id=job.id, error_type=type(exc).__name__)
            continue
        if not alive:
            log.warning("lease_lost", job_id=job.id)
            return


def main() -> None:
    settings = Settings()
    configure_logging(settings.log_level)

    async def runner() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)
        await run_worker(settings, stop)

    asyncio.run(runner())
