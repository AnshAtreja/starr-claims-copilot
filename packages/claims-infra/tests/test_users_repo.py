"""Accounts and sessions: the database never holds a password or anything that signs someone in."""

import asyncio
from datetime import timedelta
from typing import Any

from claims_core.review import Role
from claims_infra.db.users_repo import User, add_user, find_user, sign_in, sign_out, signed_in
from claims_infra.passwords import hash_password, verify_password

HOUR = timedelta(hours=1)


async def asha(conn: Any) -> User:
    await add_user(conn, "asha", "Asha Bhide", Role.OFFICER, "a long password")
    found = await find_user(conn, "asha")
    assert found is not None
    return found[0]


def test_a_password_is_checked_against_a_salted_hash() -> None:
    first, second = hash_password("a long password"), hash_password("a long password")
    assert first != second
    assert "a long password" not in first
    assert verify_password("a long password", first)
    assert not verify_password("a long passwore", first)


def test_a_session_ends_at_sign_out_or_when_its_time_is_up(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            user = await asha(conn)
            token = await sign_in(conn, user, lifetime=HOUR)
            other = await sign_in(conn, user, lifetime=HOUR)
            assert await signed_in(conn, token) == user
            await sign_out(conn, user, token)
            assert await signed_in(conn, token) is None
            assert await signed_in(conn, other) == user  # the other browser stays signed in
            late = await sign_in(conn, user, lifetime=timedelta(seconds=-1))
            assert await signed_in(conn, late) is None
            assert await signed_in(conn, "made up") is None

    asyncio.run(scenario())


def test_the_database_holds_neither_the_password_nor_the_token(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            token = await sign_in(conn, await asha(conn), lifetime=HOUR)
            stored = await (await conn.execute("select * from users, sessions")).fetchall()
            events = await (await conn.execute("select * from audit_events")).fetchall()
            everything = str((stored, events))
            assert token not in everything
            assert "a long password" not in everything
            assert [event["event_type"] for event in events] == ["signed_in"]

    asyncio.run(scenario())


def test_an_account_that_exists_is_left_as_it_is(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            await asha(conn)
            assert not await add_user(conn, "ASHA", "Somebody", Role.SUPERVISOR, "another password")
            found = await find_user(conn, " Asha ")
            assert found is not None
            user, stored = found
            assert (user.name, user.role) == ("Asha Bhide", Role.OFFICER)
            assert verify_password("a long password", stored)

    asyncio.run(scenario())
