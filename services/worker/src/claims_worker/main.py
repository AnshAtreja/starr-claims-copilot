"""The worker process: reads the claims, a few at a time, and answers what officers ask about them.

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
from claims_infra.chat.model import LlmClaimChat
from claims_infra.core_system.factory import connect_core
from claims_infra.db.bills_repo import PostgresBillRegister
from claims_infra.db.claims_repo import PROCESS_CLAIM
from claims_infra.db.hospitals_repo import PostgresHospitalDirectory
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import Pool, open_pool
from claims_infra.db.reply_cache import PostgresReplyCache
from claims_infra.documents.ocr import TesseractOcr
from claims_infra.extraction.hindi import LlmHindiReader
from claims_infra.extraction.reader import LlmPageReader
from claims_infra.llm.factory import build_gateway
from claims_infra.llm.gateway import LlmGateway
from claims_infra.queue import JobQueue
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage
from claims_worker import chat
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
    pool = await open_pool(settings.database_url, max_size=(at_once + chat.AT_ONCE) * 2 + 2)
    try:
        async with pool.connection() as conn:
            await migrate(conn)
        async with (
            # trust_env=False: never send .netrc credentials or env proxies to a URL a request named
            httpx2.AsyncClient(timeout=30.0, trust_env=False) as downloads,
            connect_core(settings) as core,
        ):
            sink = ClaimCallSink()
            gateway = _gateway(settings, pool, sink)
            deps = _deps(settings, pool, rulebook, gateway, core)
            storage = LocalStorage(
                Path(settings.storage_local_root), keep_free_mb=settings.storage_keep_free_mb
            )
            ctx = WorkerContext(pool, storage, downloads, deps, sink, settings)
            answers = LlmClaimChat(gateway) if gateway else None
            log.info("worker_started", concurrency=at_once, mock_core=settings.core_use_mock)
            async with asyncio.TaskGroup() as lanes:
                lanes.create_task(_serve_claims(ctx, stop))
                lanes.create_task(chat.serve_questions(ctx, answers, stop))
    finally:
        await pool.close()


async def _serve_claims(ctx: WorkerContext, stop: asyncio.Event) -> None:
    await serve(
        JobQueue(ctx.pool, [PROCESS_CLAIM], owner=owner_name()),
        partial(process_claim, ctx=ctx), partial(mark_failed, ctx=ctx),
        at_once=ctx.settings.worker_concurrency, poll_s=ctx.settings.worker_poll_seconds, stop=stop,
        has_room=ctx.storage.has_room,
    )  # fmt: skip


def _gateway(settings: Settings, pool: Pool, sink: ClaimCallSink) -> LlmGateway | None:
    """None when no model is to be asked, and then none needs a key: the switch covers every model
    task."""
    if not settings.extract_with_model:
        return None
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()  # prices in force at start-up
    return build_gateway(settings, cache=PostgresReplyCache(pool), today=today, sink=sink)


def _deps(
    settings: Settings, pool: Pool, rulebook: RuleBook, gateway: LlmGateway | None,
    core: PolicyDirectory,
) -> Deps:  # fmt: skip
    return Deps(
        TesseractOcr(settings.ocr_languages),
        LlmPageReader(gateway) if gateway else None,
        rulebook,
        PostgresBillRegister(pool),
        hindi=LlmHindiReader(gateway) if gateway else None,
        categoriser=LlmLineCategoriser(gateway) if gateway else None,
        interpreter=LlmClauseInterpreter(gateway) if gateway else None,
        policies=core,
        hospitals=PostgresHospitalDirectory(pool),
        concurrency=settings.worker_page_concurrency,
    )


def main() -> None:
    run_process(run_worker)
