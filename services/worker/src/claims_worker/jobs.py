"""Runs queued jobs: leases them, keeps each lease alive while its job runs, records how it ended.

Two processes use it, each for its own kind of job: the claim pipeline (main.py) and the core sync
(core_sync.py). So a slow or dead core system never holds up the reading of claims.
"""

import asyncio
import os
import signal
import socket
import tempfile
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

import structlog
from structlog.contextvars import bind_contextvars

from claims_infra.errors import LlmConfigError, ResidencyError, WorkerLostError
from claims_infra.logs import configure_logging
from claims_infra.queue import Job, JobQueue
from claims_infra.settings import Settings

log = structlog.get_logger()


@dataclass(frozen=True)
class Failure:
    """What ended a job for good."""

    error: str  # as it is recorded, for operators
    exc: Exception


type Work = Callable[[Job], Awaitable[None]]
type GiveUp = Callable[[Job, Failure], Awaitable[None]]
type HasRoom = Callable[[], bool]  # on the disk, for what a job writes

_NEVER_RETRY = (LlmConfigError, ResidencyError)  # the same input fails the same way

# Every step has its own, shorter limit. This one is for a hang nobody thought of, which would hold
# up the claims behind it. Forty pages take half an hour when every model hangs on each of them.
JOB_LIMIT_S = 2700.0

# Touched every ten seconds. A server's health check looks at its age (infra/compose.yaml), so a
# process that hangs, or that never got as far as taking jobs, is noticed and started again.
ALIVE = Path(tempfile.gettempdir()) / "claims-worker-alive"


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
    limit_s: float = JOB_LIMIT_S,
    has_room: HasRoom = lambda: True,
) -> None:
    """Until `stop` is set; then the jobs in hand are finished. `give_up` runs when a job has
    failed for good. While `has_room` says no, jobs wait in the queue."""
    slots, had_room = asyncio.Semaphore(at_once), True
    async with asyncio.TaskGroup() as group:
        life = group.create_task(_show_life())
        while not stop.is_set():
            await slots.acquire()
            room = has_room()
            if room != had_room:  # said once, not at every look
                log.warning("disk_has_room_again" if room else "disk_nearly_full_jobs_wait")
            had_room = room
            job = await queue.lease() if room else None
            if job is None:
                slots.release()
                with suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), poll_s)
                continue
            running = group.create_task(_run(job, queue, work, give_up, limit_s))
            running.add_done_callback(lambda _: slots.release())
        life.cancel()


async def _show_life() -> None:
    while True:
        ALIVE.touch()
        await asyncio.sleep(10)


async def _run(job: Job, queue: JobQueue, work: Work, give_up: GiveUp, limit_s: float) -> None:
    bind_contextvars(  # on every log line of this job, and of no other: each runs in its own task
        kind=job.kind, job_id=job.id, claim_id=job.payload.get("claim_id"), attempt=job.attempts
    )
    beat = asyncio.create_task(_heartbeat(queue, job))
    limit = asyncio.timeout(limit_s)
    try:
        async with limit:
            if job.spent:
                raise WorkerLostError(f"the worker stopped in the last of {job.max_attempts} tries")
            await work(job)
        await queue.complete(job)
        log.info("job_done")
    except Exception as exc:  # any failure is recorded on the job; the worker itself carries on
        reason = f"cut off after {limit_s:g} s" if limit.expired() else exc
        error = f"{type(exc).__name__}: {reason}"[:500]
        retryable = is_retryable(exc)
        dead = await queue.fail(job, error, retryable=retryable)
        log.warning("job_failed", error_type=type(exc).__name__, retryable=retryable, dead=dead)
        if dead:
            await give_up(job, Failure(error, exc))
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
