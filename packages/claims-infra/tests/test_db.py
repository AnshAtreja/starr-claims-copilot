"""Postgres adapters against a real database (skipped when none is reachable)."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

import psycopg
import pytest
from psycopg.types.json import Jsonb

from claims_infra.db.audit import append_event, verify_chain
from claims_infra.db.claims_repo import (
    NewClaim,
    NewFile,
    create_claim,
    get_claim,
    get_files,
    unique_names,
)
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import Pool

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]


def new_claim(key: str = "request-1") -> NewClaim:
    files = [NewFile("scan.pdf", source_url="https://files.test/1"),
             NewFile("scan.pdf", source_url="https://files.test/2")]  # fmt: skip
    return NewClaim("CLM-T1", "POL-T1", "eval_hook", True, key, files)


def test_migrations_run_once(db: PoolFactory) -> None:
    async def scenario() -> list[str]:
        async with db() as pool, pool.connection() as conn:
            return await migrate(conn)

    assert asyncio.run(scenario()) == []  # the fixture applied them already


def test_a_result_of_the_version_before_is_that_of_an_inpatient_claim(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            before, during, after, unread = [
                (await create_claim(conn, new_claim(key)))[0] for key in "abcd"
            ]

            async def write(claim_id: UUID, result: dict[str, str]) -> None:
                await conn.execute(
                    "update claims set result = %s where id = %s", (Jsonb(result), claim_id)
                )

            # The database as it was before CR-001, with a claim that has been read
            await conn.execute("alter table claims drop claim_type, drop network_from")
            await conn.execute("drop table hospitals, questions")
            await conn.execute("delete from schema_migrations where version >= '0009'")
            await write(before, {"decision": "approve"})
            assert "0009_claim_type_and_network" in await migrate(conn)
            await write(during, {"decision": "approve"})  # the old worker ends its last claim
            await write(after, {"decision": "approve", "claim_type": "daycare"})
            rows = await (await conn.execute("select id, claim_type from claims")).fetchall()
            assert {row["id"]: row["claim_type"] for row in rows} == {
                before: "inpatient", during: "inpatient", after: "daycare", unread: None,
            }  # fmt: skip

    asyncio.run(scenario())


def test_the_same_request_twice_is_one_claim_with_one_job(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            first, created = await create_claim(conn, new_claim())
            again, created_again = await create_claim(conn, new_claim())
            assert (created, created_again) == (True, False)
            assert again == first
            claim = await get_claim(conn, first)
            assert claim is not None
            assert (claim.status, claim.progress, claim.network) == ("received", 0, True)
            files = await get_files(conn, first)
            assert [f.name for f in files] == ["scan.pdf", "scan.pdf~2"]
            jobs = await (await conn.execute("select kind, payload from jobs")).fetchall()
            assert jobs == [{"kind": "process_claim", "payload": {"claim_id": str(first)}}]
            cursor = await conn.execute("select event_type, claim_id from audit_events")
            assert await cursor.fetchall() == [{"event_type": "claim_received", "claim_id": first}]

    asyncio.run(scenario())


def test_repeated_file_names_get_their_position() -> None:
    assert unique_names(["a.pdf", "b.pdf", "a.pdf", "a.pdf"]) == [
        "a.pdf", "b.pdf", "a.pdf~3", "a.pdf~4",
    ]  # fmt: skip


def test_audit_events_link_into_a_chain_that_detects_edits(db: PoolFactory) -> None:
    async def scenario() -> None:
        async with db() as pool:
            for n in range(3):
                async with pool.connection() as conn, conn.transaction():
                    await append_event(conn, actor="user:officer-1", event_type="test",
                                       payload={"n": n})  # fmt: skip
            async with pool.connection() as conn:
                assert await verify_chain(conn) is None
                cursor = await conn.execute(
                    "select id, prev_hash, hash from audit_events order by id"
                )
                rows = await cursor.fetchall()
                assert rows[0]["prev_hash"] is None
                assert [r["prev_hash"] for r in rows[1:]] == [r["hash"] for r in rows[:-1]]
                # Tampering needs the trigger switched off first (only a superuser can) ...
                await conn.execute(
                    "alter table audit_events disable trigger audit_events_no_update"
                )
                await conn.execute("update audit_events set payload = '{\"n\": 7}' where id = 2")
                await conn.execute("alter table audit_events enable trigger audit_events_no_update")
                # ... and is still found.
                assert await verify_chain(conn) == 2

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "statement",
    [
        "update audit_events set actor = 'x'",
        "delete from audit_events",
        "truncate audit_events cascade",
    ],
)
def test_audit_events_cannot_be_changed_or_deleted(db: PoolFactory, statement: str) -> None:
    async def scenario() -> None:
        async with db() as pool:
            async with pool.connection() as conn, conn.transaction():
                await append_event(conn, actor="system:test", event_type="test", payload={})
            async with pool.connection() as conn:
                with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
                    await conn.execute(statement)

    asyncio.run(scenario())
