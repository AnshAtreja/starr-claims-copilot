"""Run one coroutine per page with bounded concurrency."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence

from claims_worker.context import Page


async def for_each_page(
    pages: Sequence[Page], limit: int, work: Callable[[Page], Awaitable[None]]
) -> None:
    """If one page fails, the others are cancelled and that page's error is raised as itself
    (not wrapped in an ExceptionGroup), so callers can tell a retryable error from a final one."""
    gate = asyncio.Semaphore(limit)

    async def bounded(page: Page) -> None:
        async with gate:
            await work(page)

    try:
        async with asyncio.TaskGroup() as group:
            for page in pages:
                group.create_task(bounded(page))
    except ExceptionGroup as failures:
        raise failures.exceptions[0] from failures
