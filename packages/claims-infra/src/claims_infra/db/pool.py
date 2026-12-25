"""Connection pool. A value goes into a query as a parameter, never by string formatting."""

from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

type Pool = AsyncConnectionPool[Any]


def conninfo(database_url: str) -> str:
    """Settings use the SQLAlchemy-style 'postgresql+psycopg://'; psycopg wants 'postgresql://'."""
    return database_url.replace("postgresql+psycopg://", "postgresql://", 1)


async def open_pool(database_url: str, *, max_size: int = 10) -> Pool:
    pool: Pool = AsyncConnectionPool(
        conninfo(database_url),
        min_size=1,
        max_size=max_size,
        open=False,
        kwargs={"row_factory": dict_row},
    )
    await pool.open(wait=True, timeout=15)
    return pool
