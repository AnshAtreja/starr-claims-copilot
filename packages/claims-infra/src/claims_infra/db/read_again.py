"""Claims that could not be read, or only without a model, and having them read again.

- A claim that failed says why. Its officer is told which file is to blame, and can ask for another
  copy; anything else that went wrong is for an operator. It goes on after its last finished stage.
- A claim that was read while the AI service did not answer has not failed: it has a draft from what
  could be read without a model, and says so. Once the service is back it can be read properly. What
  a model did answer is in the reply cache, so only the rest is asked, and paid for.
- The same goes for a claim whose policy the core system did not answer for: no page is forgotten,
  and the policy is looked up again.
"""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from claims_core.unanswered import NO_ANSWER
from claims_infra.db.audit import append_event
from claims_infra.db.claims_repo import process_key, work_out_again
from claims_infra.errors import FileProblem, NotFailedError, NotWaitingError
from claims_infra.queue import requeue

type Conn = AsyncConnection[dict[str, Any]]


@dataclass(frozen=True)
class BadFile:
    """The file that a claim could not be read for."""

    name: str
    problem: FileProblem


async def fail_claim(
    conn: Conn, claim_id: UUID, *, error: str, bad_file: BadFile | None = None
) -> None:
    """The claim is not tried again by itself. `error` is for operators, `bad_file` for officers."""
    blamed = {"name": bad_file.name, "problem": bad_file.problem.value} if bad_file else None
    async with conn.transaction():
        await conn.execute(
            "update claims set status = 'failed', error = %s, bad_file = %s, updated_at = now()"
            " where id = %s",
            (error, Jsonb(blamed) if blamed else None, claim_id),
        )
        await append_event(
            conn, actor="system:worker", event_type="processing_failed", claim_id=claim_id,
            payload={"error": error, "problem": bad_file.problem.value if bad_file else None},
        )  # fmt: skip


async def retry_claim(conn: Conn, claim_id: UUID, *, actor: str) -> None:
    """Puts a claim whose processing failed back in the queue. It resumes after its last stage."""
    async with conn.transaction():
        cursor = await conn.execute(
            "update claims set status = 'received', error = null, bad_file = null,"
            " updated_at = now() where id = %s and status = 'failed' returning id",
            (claim_id,),
        )
        if await cursor.fetchone() is None:
            raise NotFailedError("only a failed claim can be processed again")
        await requeue(conn, process_key(claim_id))
        await _requested(conn, claim_id, actor)


async def read_again(conn: Conn, claim_id: UUID, *, actor: str) -> None:
    """Takes back the draft, and forgets the pages that a model was needed for and did not answer.
    The claim goes ahead of all that wait, because its officer is waiting."""
    async with conn.transaction():
        cursor = await conn.execute(
            "select network, network_from from claims"
            " where id = %s and status in ('ready', 'in_review') for no key update",
            (claim_id,),
        )
        claim = await cursor.fetchone()
        if claim is None:
            raise NotWaitingError("the claim does not wait for a decision")
        network = (claim["network"], claim["network_from"])
        if not await work_out_again(conn, claim_id, network=network, first=True):
            raise NotWaitingError("the claim is still being processed")
        await conn.execute(
            "update pages set read_by = null, notes = '{}',"
            " doc_type = case when classified_by <> 'guess' then doc_type end,"
            " classified_by = nullif(classified_by, 'guess')"
            " where claim_id = %s and array_to_string(notes, ' ') like %s",
            (claim_id, f"%{NO_ANSWER}%"),
        )
        await _requested(conn, claim_id, actor)


async def _requested(conn: Conn, claim_id: UUID, actor: str) -> None:
    await append_event(
        conn, actor=actor, event_type="retry_requested", claim_id=claim_id, payload={}
    )
