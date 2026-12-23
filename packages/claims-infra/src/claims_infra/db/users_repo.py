"""Who may use the workbench, and who is signed in.

A session is a random token: the browser keeps it in a cookie, and the database keeps only its
hash. Signing out deletes the row, so the token is worthless at once (ADR-0011).
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from psycopg import AsyncConnection

from claims_core.review import Role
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


async def add_user(conn: Conn, username: str, name: str, role: Role, password: str) -> bool:
    """False when the username is taken; that account is left as it is."""
    cursor = await conn.execute(
        "insert into users (id, username, name, role, password_hash) values (%s, %s, %s, %s, %s)"
        " on conflict (username) do nothing returning id",
        (uuid4(), username.lower(), name, role.value, hash_password(password)),
    )
    return await cursor.fetchone() is not None


async def find_user(conn: Conn, username: str) -> tuple[User, str] | None:
    """The user and their password hash."""
    cursor = await conn.execute(
        "select id, username, name, role, password_hash from users where username = %s",
        (username.strip().lower(),),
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
        await append_event(conn, actor=user.actor, event_type="signed_in", payload={})
    return token


async def signed_in(conn: Conn, token: str) -> User | None:
    cursor = await conn.execute(
        "select u.id, u.username, u.name, u.role from sessions s join users u on u.id = s.user_id"
        " where s.token_sha256 = %s and s.expires_at > now()",
        (_digest(token),),
    )
    row = await cursor.fetchone()
    return _user(row) if row else None


async def sign_out(conn: Conn, user: User, token: str) -> None:
    async with conn.transaction():
        await conn.execute("delete from sessions where token_sha256 = %s", (_digest(token),))
        await append_event(conn, actor=user.actor, event_type="signed_out", payload={})


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _user(row: dict[str, Any]) -> User:
    return User(row["id"], row["username"], row["name"], Role(row["role"]))
