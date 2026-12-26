"""Hash-chained, append-only audit log (AGENTS.md rule 7): what was decided or changed, by whom.
Nothing leaves it again, so what is neither has its own table (ADR-0023).

Each event stores the hash of the previous one, so changing or deleting any past event breaks
every hash after it; the database also refuses UPDATE, DELETE and TRUNCATE outright. Events are
serialised with a transaction-scoped advisory lock, so the chain never forks.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

_CHAIN_LOCK = 7_403_222


def event_hash(body: dict[str, Any]) -> str:
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


async def append_event(
    conn: AsyncConnection[dict[str, Any]],
    *,
    actor: str,
    event_type: str,
    payload: dict[str, Any],
    claim_id: UUID | None = None,
) -> str:
    """Must run inside a transaction (the lock is released when it commits)."""
    await conn.execute("select pg_advisory_xact_lock(%s)", (_CHAIN_LOCK,))
    cursor = await conn.execute("select hash from audit_events order by id desc limit 1")
    row = await cursor.fetchone()
    previous = str(row["hash"]) if row else None
    at = datetime.now(UTC)
    digest = event_hash(_body(at, actor, claim_id, event_type, payload, previous))
    await conn.execute(
        "insert into audit_events (at, actor, claim_id, event_type, payload, prev_hash, hash)"
        " values (%s, %s, %s, %s, %s, %s, %s)",
        (at, actor, claim_id, event_type, Jsonb(payload), previous, digest),
    )
    return digest


def _stored_body(row: dict[str, Any]) -> dict[str, Any]:
    return _body(row["at"], row["actor"], row["claim_id"], row["event_type"], row["payload"],
                 row["prev_hash"])  # fmt: skip


def _body(
    at: datetime,
    actor: str,
    claim_id: UUID | None,
    event_type: str,
    payload: dict[str, Any],
    prev_hash: str | None,
) -> dict[str, Any]:
    return {
        "at": at.astimezone(UTC).isoformat(),
        "actor": actor,
        "claim_id": str(claim_id) if claim_id else None,
        "event_type": event_type,
        "payload": payload,
        "prev_hash": prev_hash,
    }


@dataclass(frozen=True)
class AuditEvent:
    id: int
    at: datetime
    actor: str  # system:<component>, or the name of the person
    event_type: str
    payload: dict[str, Any]
    hash: str
    intact: bool  # what is stored still gives this hash


# Written until ADR-0023. They cannot be deleted from the chain, and the chat has them all.
_CHAT_EVENTS = ["question_asked", "question_answered", "question_unanswered"]


async def claim_events(
    conn: AsyncConnection[dict[str, Any]],
    claim_id: UUID,
    *,
    before: int | None = None,
    limit: int | None = None,
) -> list[AuditEvent]:
    """What happened to a claim, the latest first: all of it, or so many before an event's id.
    What was asked in the chat stands there and not here."""
    cursor = await conn.execute(
        "select e.*, u.name from audit_events e left join users u on e.actor = 'user:' || u.id"
        " where e.claim_id = %(claim)s and (%(before)s::bigint is null or e.id < %(before)s)"
        " and e.event_type <> all(%(chat)s) order by e.id desc limit %(limit)s",
        {"claim": claim_id, "before": before, "chat": _CHAT_EVENTS, "limit": limit},
    )
    return [
        AuditEvent(row["id"], row["at"], row["name"] or row["actor"], row["event_type"],
                   row["payload"], row["hash"], event_hash(_stored_body(row)) == row["hash"])
        for row in await cursor.fetchall()
    ]  # fmt: skip


async def count_events(conn: AsyncConnection[dict[str, Any]]) -> int:
    row = await (await conn.execute("select count(*) as events from audit_events")).fetchone()
    assert row is not None
    return int(row["events"])


async def verify_chain(conn: AsyncConnection[dict[str, Any]]) -> int | None:
    """The id of the first event whose hash or link does not match, or None if the chain holds.
    Recomputes every hash from the stored fields, so any edit to a past event is found. The log only
    grows, so a named cursor reads it a thousand events at a time."""
    async with conn.transaction(), conn.cursor(name="audit_chain") as cursor:
        cursor.itersize = 1000
        await cursor.execute(
            "select id, at, actor, claim_id, event_type, payload, prev_hash, hash"
            " from audit_events order by id"
        )
        previous: str | None = None
        async for row in cursor:
            if row["prev_hash"] != previous or event_hash(_stored_body(row)) != row["hash"]:
                return int(row["id"])
            previous = row["hash"]
    return None
