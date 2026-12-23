"""The core sync process: delivers officers' decisions to the insurer's core system.

Run with `python -m claims_worker.core_sync` (`make core-sync`). Decisions are sent one at a time,
in the order they were made. At 4 s each that is over 6,000 in a working day, three times what
40,000 claims a month bring.
"""

import asyncio
from functools import partial

import structlog

from claims_infra.core_system.factory import connect_core
from claims_infra.db.decisions_repo import PUSH_DECISION
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import open_pool
from claims_infra.queue import JobQueue
from claims_infra.settings import Settings
from claims_worker.jobs import owner_name, run_process, serve
from claims_worker.push import SyncContext, push_decision, push_given_up

log = structlog.get_logger()


async def run_core_sync(settings: Settings, stop: asyncio.Event) -> None:
    pool = await open_pool(settings.database_url, max_size=3)
    try:
        async with pool.connection() as conn:
            await migrate(conn)
        async with connect_core(settings) as core:
            ctx = SyncContext(pool, core)
            queue = JobQueue(pool, [PUSH_DECISION], owner=owner_name())
            log.info("core_sync_started", mock=settings.core_use_mock)
            await serve(
                queue, partial(push_decision, ctx=ctx), partial(push_given_up, ctx=ctx),
                at_once=1, poll_s=settings.worker_poll_seconds, stop=stop,
            )  # fmt: skip
    finally:
        await pool.close()


if __name__ == "__main__":
    run_process(run_core_sync)
