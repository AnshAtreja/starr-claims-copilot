"""Fixtures shared by every package's tests.

`database_url` is a clean, migrated Postgres database for one test, and `db` opens a pool on it.
Tests that use them are skipped when no Postgres is reachable: start one with `make up` (CI runs
one as a service). The test database sits beside the development one and is rebuilt per run.

`mock_core` is the real SOAP client talking to the mock core inside the test's own process.
"""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field

import httpx2
import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from claims_infra.core_system.client import SoapCore
from claims_infra.core_system.factory import MOCK
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import Pool, conninfo, open_pool
from claims_infra.settings import Settings
from core_mock.app import create_app
from core_mock.policies import MADE_UP
from core_mock.system import CoreSystem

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
        # Without triggers, for this connection only: the audit log refuses to be emptied.
        conn.execute("set session_replication_role = replica")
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


class Wire(httpx2.AsyncBaseTransport):
    """The network between the client and the mock core. It can be cut, and it can lose answers:
    the core has then done the work, and the client cannot know."""

    def __init__(self, core: CoreSystem) -> None:
        self._core = httpx2.ASGITransport(app=create_app(core, latency=(0, 0)))
        self.cut, self.lose_answers, self.sent = False, 0, 0

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        self.sent += 1
        if self.cut:
            raise httpx2.ConnectError("refused", request=request)
        response = await self._core.handle_async_request(request)
        if self.lose_answers:
            self.lose_answers -= 1
            raise httpx2.ReadTimeout("no answer", request=request)
        return response


@dataclass
class MockCore:
    system: CoreSystem = field(init=False)
    wire: Wire = field(init=False)
    client: SoapCore = field(init=False)
    now: float = 1000.0  # both sides read this clock, and waiting moves it
    waits: list[float] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.system = CoreSystem(MADE_UP, clock=lambda: self.now)
        self.wire = Wire(self.system)
        self.client = SoapCore(
            httpx2.AsyncClient(transport=self.wire), "http://core.test/core", MOCK,
            clock=lambda: self.now, sleep=self._wait, rng=lambda: 1.0,
        )  # fmt: skip

    async def _wait(self, seconds: float) -> None:
        self.waits.append(seconds)
        self.now += seconds


@pytest.fixture
def mock_core() -> MockCore:
    return MockCore()
