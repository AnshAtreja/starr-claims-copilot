"""Runs queued jobs: leases them, keeps each lease alive while its job runs, records how it ended.

Two processes use it, each for its own kind of job: the claim pipeline (main.py) and the core sync
(core_sync.py). So a slow or dead core system never holds up the reading of claims.
"""

import asyncio
import os
import signal
import socket
from collections.abc import Awaitable, Callable
from contextlib import suppress

import structlog
from structlog.contextvars import bind_contextvars

from claims_infra.errors import DocumentError, LlmConfigError, ResidencyError
from claims_infra.logs import configure_logging
from claims_infra.queue import Job, JobQueue
from claims_infra.settings import Settings

log = structlog.get_logger()

type Work = Callable[[Job], Awaitable[None]]
type GiveUp = Callable[[Job, str], Awaitable[None]]  # the job, and its last error

_NEVER_RETRY = (DocumentError, LlmConfigError, ResidencyError)  # the same input fails the same way


def is_retryable(exc: Exception) -> bool:
    if isinstance(exc, _NEVER_RETRY):
        return False
    return bool(getattr(exc, "retryable", True))


def owner_name() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


async def serve(
    queue: JobQueue,
    work: Work,
    give_up: GiveUp,
    *,
    at_once: int,
    poll_s: float,
    stop: asyncio.Event,
) -> None:
    """Until `stop` is set; then the jobs in hand are finished. `give_up` runs when a job has
    failed for good."""
    slots = asyncio.Semaphore(at_once)
    async with asyncio.TaskGroup() as group:
        while not stop.is_set():
            await slots.acquire()
            job = await queue.lease()
            if job is None:
                slots.release()
                with suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), poll_s)
                continue
            running = group.create_task(_run(job, queue, work, give_up))
            running.add_done_callback(lambda _: slots.release())


async def _run(job: Job, queue: JobQueue, work: Work, give_up: GiveUp) -> None:
    bind_contextvars(  # on every log line of this job, and of no other: each runs in its own task
        kind=job.kind, job_id=job.id, claim_id=job.payload.get("claim_id"), attempt=job.attempts
    )
    beat = asyncio.create_task(_heartbeat(queue, job))
    try:
        await work(job)
        await queue.complete(job)
        log.info("job_done")
    except Exception as exc:  # any failure is recorded on the job; the worker itself carries on
        error = f"{type(exc).__name__}: {exc}"[:500]
        retryable = is_retryable(exc)
        dead = await queue.fail(job, error, retryable=retryable)
        log.warning("job_failed", error_type=type(exc).__name__, retryable=retryable, dead=dead)
        if dead:
            await give_up(job, error)
    finally:
        beat.cancel()


async def _heartbeat(queue: JobQueue, job: Job) -> None:
    """Extends the lease a few times per lease period while the job runs."""
    while True:
        await asyncio.sleep(queue.lease_s / 3)
        try:
            alive = await queue.extend(job)
        except Exception as exc:  # one missed beat is not fatal: the lease lasts three beats
            log.warning("heartbeat_failed", error_type=type(exc).__name__)
            continue
        if not alive:
            log.warning("lease_lost")
            return


def run_process(start: Callable[[Settings, asyncio.Event], Awaitable[None]]) -> None:
    """Runs a worker process until SIGTERM or Ctrl-C, which set the event it is given."""
    settings = Settings()
    configure_logging(settings.log_level)

    async def runner() -> None:
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, stop.set)
        await start(settings, stop)

    asyncio.run(runner())
