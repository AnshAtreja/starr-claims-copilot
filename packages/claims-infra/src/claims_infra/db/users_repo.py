"""Who may use the workbench, and who is signed in.

A session is a random token: the browser keeps it in a cookie, and the database keeps only its
hash. Signing out deletes the row, so the token is worthless at once (ADR-0011). So do blocking
somebody and giving them a new password. Every change of an account is in the audit log, and who
signed in is in the access log.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, LiteralString
from uuid import UUID, uuid4

from psycopg import AsyncConnection

from claims_core.review import Role
from claims_infra.db.access_log import log_session
from claims_infra.db.audit import append_event
from claims_infra.passwords import hash_password

type Conn = AsyncConnection[dict[str, Any]]


@dataclass(frozen=True)
class User:
    id: UUID
    username: str
    name: str
    role: Role

    @property
    def actor(self) -> str:
        """The user in the audit log."""
        return f"user:{self.id}"


@dataclass(frozen=True)
class Account:
    user: User
    blocked_at: datetime | None


async def add_user(
    conn: Conn, username: str, name: str, role: Role, password: str, *, actor: str
) -> bool:
    """False when the username is taken; that account is left as it is."""
    async with conn.transaction():
        cursor = await conn.execute(
            "insert into users (id, username, name, role, password_hash)"
            " values (%s, %s, %s, %s, %s) on conflict (username) do nothing returning id",
            (uuid4(), _known_as(username), name, role.value, hash_password(password)),
        )
        row = await cursor.fetchone()
        if row:
            payload = {"user_id": str(row["id"]), "role": role.value}
            await append_event(conn, actor=actor, event_type="user_added", payload=payload)
    return row is not None


async def set_password(conn: Conn, username: str, password: str, *, actor: str) -> bool:
    """Signs the person out everywhere as well. False when nobody has this username."""
    change = "update users set password_hash = %s where username = %s returning id"
    values = (hash_password(password), _known_as(username))
    return await _change(conn, change, values, actor=actor, event_type="password_changed")


async def set_blocked(conn: Conn, username: str, blocked: bool, *, actor: str) -> bool:
    """A blocked person is signed out at once and cannot sign in. False when nobody has this
    username."""
    change = (
        "update users set blocked_at = case when %s then coalesce(blocked_at, now()) end"
        " where username = %s returning id"
    )
    event = "user_blocked" if blocked else "user_unblocked"
    values = (blocked, _known_as(username))
    return await _change(conn, change, values, actor=actor, event_type=event)


async def _change(
    conn: Conn, change: LiteralString, values: tuple[Any, ...], *, actor: str, event_type: str
) -> bool:
    """One change of an account: the person's sessions end with it, and the audit log has it."""
    async with conn.transaction():
        row = await (await conn.execute(change, values)).fetchone()
        if row is None:
            return False
        await conn.execute("delete from sessions where user_id = %s", (row["id"],))
        payload = {"user_id": str(row["id"])}
        await append_event(conn, actor=actor, event_type=event_type, payload=payload)
    return True


async def list_users(conn: Conn) -> list[Account]:
    cursor = await conn.execute(
        "select id, username, name, role, blocked_at from users order by username"
    )
    return [Account(_user(row), row["blocked_at"]) for row in await cursor.fetchall()]


async def find_user(conn: Conn, username: str) -> tuple[User, str] | None:
    """The user and their password hash; nobody when they are blocked."""
    cursor = await conn.execute(
        "select id, username, name, role, password_hash from users"
        " where username = %s and blocked_at is null",
        (_known_as(username),),
    )
    row = await cursor.fetchone()
    return (_user(row), row["password_hash"]) if row else None


async def sign_in(conn: Conn, user: User, *, lifetime: timedelta) -> str:
    """A new session's token."""
    token = secrets.token_urlsafe(32)
    async with conn.transaction():
        await conn.execute("delete from sessions where expires_at < now()")
        await conn.execute(
            "insert into sessions (token_sha256, user_id, expires_at) values (%s, %s, now() + %s)",
            (_digest(token), user.id, lifetime),
        )
        await log_session(conn, user.id, "signed_in")
    return token


async def signed_in(conn: Conn, token: str) -> User | None:
    cursor = await conn.execute(
        "select u.id, u.username, u.name, u.role from sessions s join users u on u.id = s.user_id"
        " where s.token_sha256 = %s and s.expires_at > now() and u.blocked_at is null",
        (_digest(token),),
    )
    row = await cursor.fetchone()
    return _user(row) if row else None


async def sign_out(conn: Conn, user: User, token: str) -> None:
    async with conn.transaction():
        await conn.execute("delete from sessions where token_sha256 = %s", (_digest(token),))
        await log_session(conn, user.id, "signed_out")


def _known_as(username: str) -> str:
    """Usernames are stored in small letters; people type them as they like."""
    return username.strip().lower()


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _user(row: dict[str, Any]) -> User:
    return User(row["id"], row["username"], row["name"], Role(row["role"]))
