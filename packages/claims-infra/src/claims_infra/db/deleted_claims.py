"""Claims that should not be here, such as one that was uploaded twice (ADR-0020).

A deleted claim leaves the queue, the next claim and the counts, because its status is none of
theirs. Nothing is erased: its papers and its audit trail stay, and it can be brought back. A claim
that was decided is never deleted, since the core system has the decision.
"""

from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

from claims_infra.db.audit import append_event
from claims_infra.errors import NotDeletableError, NotDeletedError

type Conn = AsyncConnection[dict[str, Any]]

DELETABLE = ("ready", "in_review", "failed")  # nobody has decided it, and no worker has it


async def delete_claim(conn: Conn, claim_id: UUID, *, reason: str, actor: str) -> None:
    """An uploaded claim gives up its key, so the same files can be uploaded once more."""
    async with conn.transaction():
        cursor = await conn.execute(
            "update claims set status = 'deleted', deleted_from = status, updated_at = now(),"
            " idempotency_key = case when source = 'upload' then idempotency_key || '/' || id"
            " else idempotency_key end"
            " where id = %s and status = any(%s) returning deleted_from",
            (claim_id, list(DELETABLE)),
        )
        row = await cursor.fetchone()
        if row is None:
            raise NotDeletableError("the claim is being read, was decided, or is already deleted")
        await append_event(
            conn, actor=actor, event_type="claim_deleted", claim_id=claim_id,
            payload={"reason": reason, "status": row["deleted_from"]},
        )  # fmt: skip


async def restore_claim(conn: Conn, claim_id: UUID, *, actor: str) -> None:
    """The claim is where it was. If somebody had it open, it waits for whoever opens it next."""
    async with conn.transaction():
        cursor = await conn.execute(
            "update claims set deleted_from = null, updated_at = now(), status ="
            " case deleted_from when 'in_review' then 'ready' else deleted_from end"
            " where id = %s and status = 'deleted' returning id",
            (claim_id,),
        )
        if await cursor.fetchone() is None:
            raise NotDeletedError("the claim is not deleted")
        await append_event(
            conn, actor=actor, event_type="claim_restored", claim_id=claim_id, payload={}
        )
