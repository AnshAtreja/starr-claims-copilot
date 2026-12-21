"""Fixtures shared by every package's tests.

`database_url` is a clean, migrated Postgres database for one test, and `db` opens a pool on it.
Tests that use them are skipped when no Postgres is reachable: start one with `make up` (CI runs
one as a service). The test database sits beside the development one and is rebuilt per run.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from claims_infra.db.migrate import migrate
from claims_infra.db.pool import Pool, conninfo, open_pool
from claims_infra.settings import Settings

TEST_DATABASE = "starr_test"

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]


@pytest.fixture(scope="session")
def _test_database() -> str:
    admin = conninfo(Settings().database_url)
    name = sql.Identifier(TEST_DATABASE)
    try:
        with psycopg.connect(admin, autocommit=True, connect_timeout=3) as conn:
            conn.execute(sql.SQL("drop database if exists {} with (force)").format(name))
            conn.execute(sql.SQL("create database {}").format(name))
    except psycopg.OperationalError:
        pytest.skip("no Postgres reachable (start it with `make up`)")
    url = make_conninfo(admin, dbname=TEST_DATABASE)
    asyncio.run(_migrate(url))
    return url


async def _migrate(url: str) -> None:
    async with await psycopg.AsyncConnection.connect(url, row_factory=dict_row) as conn:
        await migrate(conn)


@pytest.fixture
def database_url(_test_database: str) -> str:
    with psycopg.connect(_test_database, autocommit=True) as conn:
        rows = conn.execute(
            "select tablename from pg_tables"
            " where schemaname = 'public' and tablename <> 'schema_migrations'"
        ).fetchall()
        tables = sql.SQL(", ").join(sql.Identifier(row[0]) for row in rows)
        conn.execute(sql.SQL("truncate {} restart identity cascade").format(tables))
    return _test_database


@pytest.fixture
def db(database_url: str) -> PoolFactory:
    """`async with db() as pool:` inside a test's own event loop (tests call asyncio.run)."""

    @asynccontextmanager
    async def connect() -> AsyncIterator[Pool]:
        pool = await open_pool(database_url, max_size=4)
        try:
            yield pool
        finally:
            await pool.close()

    return connect
