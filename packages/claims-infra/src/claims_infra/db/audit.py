"""Hash-chained, append-only audit log (AGENTS.md rule 7).

Each event stores the hash of the previous one, so changing or deleting any past event breaks
every hash after it; a database trigger also refuses UPDATE and DELETE outright. Events are
serialised with a transaction-scoped advisory lock, so the chain never forks.
"""

import hashlib
import json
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


async def verify_chain(conn: AsyncConnection[dict[str, Any]]) -> int | None:
    """The id of the first event whose hash or link does not match, or None if the chain holds.
    Recomputes every hash from the stored fields, so any edit to a past event is found."""
    cursor = await conn.execute(
        "select id, at, actor, claim_id, event_type, payload, prev_hash, hash"
        " from audit_events order by id"
    )
    previous: str | None = None
    async for row in cursor:
        body = _body(row["at"], row["actor"], row["claim_id"], row["event_type"], row["payload"],
                     row["prev_hash"])  # fmt: skip
        if row["prev_hash"] != previous or event_hash(body) != row["hash"]:
            return int(row["id"])
        previous = row["hash"]
    return None
