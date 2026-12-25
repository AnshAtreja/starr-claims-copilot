"""The Postgres job queue: leases, skip-locked concurrency, retries, dead letters and fencing."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from typing import Any

import pytest

from claims_infra.db.pool import Pool
from claims_infra.queue import JobQueue, enqueue, requeue

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]


def queue(pool: Pool, **kwargs: Any) -> JobQueue:
    # no jitter: retry at once
    return JobQueue(pool, ["test"], owner="test", rng=lambda: 0.0, **kwargs)


async def add(pool: Pool, n: int = 1, **kwargs: Any) -> list[int | None]:
    async with pool.connection() as conn:
        return [await enqueue(conn, "test", {"n": i}, **kwargs) for i in range(n)]


async def status_of(pool: Pool, job_id: int) -> dict[str, Any]:
    async with pool.connection() as conn:
        cursor = await conn.execute("select status, attempts, last_error from jobs where id = %s",
                                    (job_id,))  # fmt: skip
        row = await cursor.fetchone()
    assert row is not None
    return row


def test_two_workers_never_lease_the_same_job(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            await add(pool, 2)
            a, b = queue(pool), queue(pool)
            first, second = await asyncio.gather(a.lease(), b.lease())
            assert first is not None
            assert second is not None
            assert {first.id, second.id} == {1, 2}
            assert await a.lease() is None

    asyncio.run(scenario())


def test_a_completed_job_is_not_leased_again(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            await add(pool)
            q = queue(pool)
            job = await q.lease()
            assert job is not None
            await q.complete(job)
            assert await q.lease() is None
            assert (await status_of(pool, job.id))["status"] == "done"

    asyncio.run(scenario())


def test_a_failed_job_is_retried_then_dead_lettered(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            await add(pool, max_attempts=2)
            q = queue(pool)
            job = await q.lease()
            assert job is not None
            assert job.attempts == 1
            assert not await q.fail(job, "boom", retryable=True)
            retry = await q.lease()
            assert retry is not None
            assert retry.attempts == 2
            assert await q.fail(retry, "boom again", retryable=True)
            assert await q.lease() is None
            assert await status_of(pool, job.id) == {
                "status": "dead", "attempts": 2, "last_error": "boom again",
            }  # fmt: skip

    asyncio.run(scenario())


def test_a_non_retryable_failure_is_dead_at_once(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            await add(pool)
            q = queue(pool)
            job = await q.lease()
            assert job is not None
            assert await q.fail(job, "corrupt file", retryable=False)
            assert (await status_of(pool, job.id))["status"] == "dead"

    asyncio.run(scenario())


def test_an_expired_lease_is_taken_over_and_the_old_holder_is_fenced_off(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            await add(pool)
            crashed, rescuer = queue(pool), queue(pool)
            stale = await crashed.lease()
            assert stale is not None
            assert await crashed.extend(stale)
            async with pool.connection() as conn:  # the holder stops sending heartbeats ...
                await conn.execute("update jobs set lease_expires_at = now() - interval '1 second'")
            fresh = await rescuer.lease()  # ... so another worker takes the job over
            assert fresh is not None
            assert (fresh.id, fresh.attempts) == (stale.id, 2)
            assert not await crashed.extend(stale)
            await crashed.complete(stale)  # a late finish from the old holder changes nothing
            assert (await status_of(pool, stale.id))["status"] == "running"
            await rescuer.complete(fresh)
            assert (await status_of(pool, stale.id))["status"] == "done"

    asyncio.run(scenario())


def test_a_job_that_takes_its_worker_down_every_time_is_not_tried_for_ever(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            await add(pool, max_attempts=2)
            handed_out = []
            for _ in range(3):  # nobody says how the attempt ended: the worker is gone
                job = await queue(pool).lease()
                assert job is not None
                handed_out.append((job.attempts, job.spent))
                async with pool.connection() as conn:
                    await conn.execute("update jobs set lease_expires_at = now() - interval '1 s'")
            assert handed_out == [(1, False), (2, False), (3, True)]
            last = await queue(pool).lease()
            assert last is not None
            assert await queue(pool).fail(last, "worker lost", retryable=True)  # to give it up
            assert (await status_of(pool, last.id))["status"] == "dead"
            assert await queue(pool).lease() is None

    asyncio.run(scenario())


def test_a_worker_leases_only_the_kinds_of_job_it_takes(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn:
                await enqueue(conn, "other", {})
            assert await queue(pool).lease() is None
            job = await JobQueue(pool, ["test", "other"], owner="both").lease()
            assert job is not None
            assert job.kind == "other"

    asyncio.run(scenario())


def test_only_a_job_that_is_over_can_be_put_back(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            await enqueue(conn, "test", {}, idempotency_key="k", max_attempts=1)
            await conn.commit()
            assert not await requeue(conn, "k")  # still waiting
            q = queue(pool)
            job = await q.lease()
            assert job is not None
            assert not await requeue(conn, "k")  # running
            await conn.commit()
            assert await q.fail(job, "boom", retryable=True)
            assert await requeue(conn, "k")  # dead
            await conn.commit()
            again = await q.lease()
            assert again is not None
            assert again.attempts == 1  # a fresh set of attempts
            assert not await requeue(conn, "unknown")

    asyncio.run(scenario())


def test_a_job_put_back_first_goes_before_all_that_wait(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            q = queue(pool)
            await add(pool, 1, idempotency_key="k")
            done = await q.lease()
            assert done is not None
            await q.complete(done)
            await add(pool, 2)
            async with pool.connection() as conn:
                assert await requeue(conn, "k", first=True)
            following = await q.lease()
            assert following is not None
            assert following.id == done.id

    asyncio.run(scenario())


def test_enqueue_with_the_same_idempotency_key_adds_one_job(db: PoolFactory) -> None:
    async def scenario() -> list[int | None]:
        async with db() as pool:
            return await add(pool, 1, idempotency_key="k") + await add(pool, 1, idempotency_key="k")

    assert asyncio.run(scenario()) == [1, None]


@pytest.mark.parametrize(("attempts", "ceiling"), [(1, 5), (2, 10), (3, 20), (8, 600), (20, 600)])
def test_backoff_doubles_up_to_a_cap(attempts: int, ceiling: float) -> None:
    q = JobQueue(None, [], owner="test", rng=lambda: 1.0)  # type: ignore[arg-type]
    assert q.backoff_s(attempts) == ceiling
