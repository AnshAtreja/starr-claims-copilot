"""Accounts and sessions: the database never holds a password or anything that signs someone in."""

import asyncio
from datetime import timedelta
from typing import Any

from claims_core.review import Role
from claims_infra.db.users_repo import (
    User,
    add_user,
    find_user,
    list_users,
    set_blocked,
    set_password,
    sign_in,
    sign_out,
    signed_in,
)
from claims_infra.passwords import hash_password, verify_password

HOUR = timedelta(hours=1)


async def asha(conn: Any) -> User:
    await add_user(conn, "asha", "Asha Bhide", Role.OFFICER, "a long password", actor="test")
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
            entries = await (await conn.execute("select * from access_log")).fetchall()
            everything = str((stored, events, entries))
            assert token not in everything
            assert "a long password" not in everything
            assert [event["event_type"] for event in events] == ["user_added"]
            assert [entry["event"] for entry in entries] == ["signed_in"]

    asyncio.run(scenario())


def test_an_account_that_exists_is_left_as_it_is(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            await asha(conn)
            again = ("ASHA", "Somebody", Role.SUPERVISOR, "another password")
            assert not await add_user(conn, *again, actor="test")
            found = await find_user(conn, " Asha ")
            assert found is not None
            user, stored = found
            assert (user.name, user.role) == ("Asha Bhide", Role.OFFICER)
            assert verify_password("a long password", stored)

    asyncio.run(scenario())


def test_a_blocked_person_is_out_at_once_and_stays_out_until_let_back_in(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            user = await asha(conn)
            token = await sign_in(conn, user, lifetime=HOUR)
            assert await set_blocked(conn, " Asha", True, actor="test")
            assert await signed_in(conn, token) is None
            assert await find_user(conn, "asha") is None
            # a sign-in that had checked the password just before the block
            assert await signed_in(conn, await sign_in(conn, user, lifetime=HOUR)) is None
            (account,) = await list_users(conn)
            assert account.user == user  # decisions made earlier still carry the name
            assert account.blocked_at is not None
            assert await set_blocked(conn, "asha", False, actor="test")
            assert await find_user(conn, "asha") is not None
            assert await signed_in(conn, token) is None  # an old cookie does not come back to life

    asyncio.run(scenario())


def test_a_new_password_replaces_the_old_one_and_ends_every_session(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            token = await sign_in(conn, await asha(conn), lifetime=HOUR)
            assert await set_password(conn, "asha", "quite another one", actor="test")
            assert await signed_in(conn, token) is None
            found = await find_user(conn, "asha")
            assert found is not None
            assert verify_password("quite another one", found[1])
            assert not verify_password("a long password", found[1])

    asyncio.run(scenario())


def test_nothing_happens_to_a_name_nobody_has(db) -> None:
    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            assert not await set_password(conn, "nobody", "a long password", actor="test")
            assert not await set_blocked(conn, "nobody", True, actor="test")
            assert await (await conn.execute("select * from audit_events")).fetchall() == []

    asyncio.run(scenario())
