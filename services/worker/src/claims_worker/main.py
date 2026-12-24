"""The claim worker process: leases process_claim jobs and runs them, a few claims at a time.

Run with `python -m claims_worker`. SIGTERM finishes the claims in hand and stops taking new ones;
a claim cut off mid-way is picked up again when its lease expires.
"""

import asyncio
from datetime import datetime
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx2
import structlog

from claims_core.policy import RuleBook
from claims_core.ports import PolicyDirectory
from claims_infra.adjudication.categoriser import LlmLineCategoriser
from claims_infra.adjudication.interpreter import LlmClauseInterpreter
from claims_infra.core_system.factory import connect_core
from claims_infra.db.bills_repo import PostgresBillRegister
from claims_infra.db.claims_repo import PROCESS_CLAIM
from claims_infra.db.hospitals_repo import PostgresHospitalDirectory
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import Pool, open_pool
from claims_infra.db.reply_cache import PostgresReplyCache
from claims_infra.documents.ocr import TesseractOcr
from claims_infra.extraction.reader import LlmPageReader
from claims_infra.llm.factory import build_gateway
from claims_infra.queue import JobQueue
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage
from claims_worker.calls import ClaimCallSink
from claims_worker.context import Deps
from claims_worker.jobs import owner_name, run_process, serve
from claims_worker.process import WorkerContext, mark_failed, process_claim

log = structlog.get_logger()


async def run_worker(settings: Settings, stop: asyncio.Event) -> None:
    rulebook = load_rulebook(Path(settings.rulesets_dir))  # a bad ruleset stops the start-up
    versions = sorted(r.version for r in rulebook.rulesets)
    log.info("rulesets_loaded", versions=versions, terms=rulebook.terms.version)
    at_once = settings.worker_concurrency
    pool = await open_pool(settings.database_url, max_size=at_once * 2 + 2)
    try:
        async with pool.connection() as conn:
            await migrate(conn)
        async with (
            # trust_env=False: never send .netrc credentials or env proxies to a URL a request named
            httpx2.AsyncClient(timeout=30.0, trust_env=False) as downloads,
            connect_core(settings) as core,
        ):
            sink = ClaimCallSink()
            deps = _deps(settings, pool, rulebook, sink, core)
            storage = LocalStorage(Path(settings.storage_local_root))
            ctx = WorkerContext(pool, storage, downloads, deps, sink, settings)
            queue = JobQueue(pool, [PROCESS_CLAIM], owner=owner_name())
            log.info("worker_started", concurrency=at_once, mock_core=settings.core_use_mock)
            await serve(
                queue, partial(process_claim, ctx=ctx), partial(mark_failed, ctx=ctx),
                at_once=at_once, poll_s=settings.worker_poll_seconds, stop=stop,
            )  # fmt: skip
    finally:
        await pool.close()


def _deps(
    settings: Settings, pool: Pool, rulebook: RuleBook, sink: ClaimCallSink, core: PolicyDirectory
) -> Deps:
    gateway = None  # no model is asked, and none needs a key: the switch covers every model task
    if settings.extract_with_model:
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()  # prices in force at start-up
        gateway = build_gateway(settings, cache=PostgresReplyCache(pool), today=today, sink=sink)
    return Deps(
        TesseractOcr(settings.ocr_languages),
        LlmPageReader(gateway) if gateway else None,
        rulebook,
        PostgresBillRegister(pool),
        categoriser=LlmLineCategoriser(gateway) if gateway else None,
        interpreter=LlmClauseInterpreter(gateway) if gateway else None,
        policies=core,
        hospitals=PostgresHospitalDirectory(pool),
        concurrency=settings.worker_page_concurrency,
    )


def main() -> None:
    run_process(run_worker)
