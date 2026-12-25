"""Postgres job queue (ADR-0002).

- Enqueue in the same transaction as the change that causes the job, so neither exists alone.
- Workers lease one job at a time with SELECT ... FOR UPDATE SKIP LOCKED: two workers never get
  the same job, and nobody waits on a locked row. Each worker takes only the kinds it names.
- A lease expires: a job whose worker died comes back to the queue by itself. A live worker
  extends its lease with a heartbeat, so a long claim is never handed to a second worker.
- Every lease carries a fresh token, and complete, fail and extend match on it: a worker whose
  lease was taken over can no longer change the job (a fencing token).
- Failures retry with exponential backoff and full jitter; after max attempts the job is dead
  (dead letter) and stays in the table for an operator to inspect and re-queue.
- An attempt counts from its start, so one that takes its worker down counts too. A job that has
  used up its attempts this way is handed out once more, only to be given up (`Job.spent`).
"""

import random
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

type Conn = AsyncConnection[dict[str, Any]]


@dataclass(frozen=True)
class Job:
    id: int
    kind: str
    payload: dict[str, Any]
    attempts: int  # including the current one
    max_attempts: int
    lease: str  # this lease's token

    @property
    def spent(self) -> bool:
        """Its worker died during the last attempt it had. Do not run it: give it up."""
        return self.attempts > self.max_attempts


async def enqueue(
    conn: Conn,
    kind: str,
    payload: dict[str, Any],
    *,
    idempotency_key: str | None = None,
    max_attempts: int = 5,
) -> int | None:
    """The new job's id, or None when a job with this idempotency key already exists."""
    cursor = await conn.execute(
        "insert into jobs (kind, payload, idempotency_key, max_attempts) values (%s, %s, %s, %s)"
        " on conflict (idempotency_key) do nothing returning id",
        (kind, Jsonb(payload), idempotency_key, max_attempts),
    )
    row = await cursor.fetchone()
    return int(row["id"]) if row else None


async def requeue(conn: Conn, idempotency_key: str, *, first: bool = False) -> bool:
    """Puts a finished or dead job back, to run again from its first attempt; `first` puts it ahead
    of all that wait, for a person who is waiting. False when there is nothing to put back: it is
    still queued or running, or never existed."""
    cursor = await conn.execute(
        "update jobs set status = 'queued', attempts = 0, last_error = null, updated_at = now(),"
        " run_after = case when %s then timestamptz 'epoch' else now() end"
        " where idempotency_key = %s and status in ('done', 'dead') returning id",
        (first, idempotency_key),
    )
    return await cursor.fetchone() is not None


_LEASE = """
update jobs set status = 'running', attempts = attempts + 1, lease_owner = %(lease)s,
       lease_expires_at = now() + make_interval(secs => %(seconds)s), updated_at = now()
 where id = (
       select id from jobs
        where kind = any(%(kinds)s)
          and ((status = 'queued' and run_after <= now())
               or (status = 'running' and lease_expires_at < now()))
        order by run_after, id
        for update skip locked
        limit 1)
returning id, kind, payload, attempts, max_attempts
"""


class JobQueue:
    def __init__(
        self,
        pool: AsyncConnectionPool[Any],
        kinds: Sequence[str],
        *,
        owner: str,
        lease_s: int = 120,
        base_delay_s: float = 5.0,
        max_delay_s: float = 600.0,
        rng: Callable[[], float] = random.random,
    ) -> None:
        self._pool, self._kinds, self._owner, self.lease_s = pool, list(kinds), owner, lease_s
        self._base, self._cap, self._rng = base_delay_s, max_delay_s, rng

    async def lease(self) -> Job | None:
        token = f"{self._owner}/{secrets.token_hex(6)}"
        async with self._pool.connection() as conn:
            cursor = await conn.execute(
                _LEASE, {"kinds": self._kinds, "lease": token, "seconds": self.lease_s}
            )
            row = await cursor.fetchone()
        if row is None:
            return None
        return Job(
            row["id"], row["kind"], row["payload"], row["attempts"], row["max_attempts"], token
        )

    async def extend(self, job: Job) -> bool:
        """Heartbeat. False when the lease was lost (expired and taken by another worker)."""
        async with self._pool.connection() as conn:
            cursor = await conn.execute(
                "update jobs set lease_expires_at = now() + make_interval(secs => %s),"
                " updated_at = now() where id = %s and lease_owner = %s and status = 'running'"
                " returning id",
                (self.lease_s, job.id, job.lease),
            )
            return await cursor.fetchone() is not None

    async def complete(self, job: Job) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                "update jobs set status = 'done', lease_owner = null, lease_expires_at = null,"
                " last_error = null, updated_at = now() where id = %s and lease_owner = %s",
                (job.id, job.lease),
            )

    def backoff_s(self, attempts: int) -> float:
        """Full jitter: anywhere between zero and the exponential ceiling, so retries spread out."""
        return self._rng() * min(self._cap, self._base * 2 ** (attempts - 1))

    async def fail(self, job: Job, error: str, *, retryable: bool) -> bool:
        """Re-queue with backoff, or dead-letter it. True when the job is now dead."""
        dead = not retryable or job.attempts >= job.max_attempts
        async with self._pool.connection() as conn:
            await conn.execute(
                "update jobs set status = %s, run_after = now() + make_interval(secs => %s),"
                " lease_owner = null, lease_expires_at = null, last_error = %s, updated_at = now()"
                " where id = %s and lease_owner = %s",
                ("dead" if dead else "queued", self.backoff_s(job.attempts), error[:2000],
                 job.id, job.lease),
            )  # fmt: skip
        return dead
