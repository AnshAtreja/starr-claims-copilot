"""Claims, their files and the job that processes them. Every write is idempotent.

Creating a claim writes the claim, its files, the processing job and an audit event in one
transaction: either all of them exist or none does (no claim without a job, no orphan job).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from claims_core.decision import Outcome
from claims_infra.db.audit import append_event
from claims_infra.errors import NotFailedError
from claims_infra.queue import enqueue, requeue

type Conn = AsyncConnection[dict[str, Any]]

# Who said whether the hospital is in the network, when the claim did not come with it: an officer,
# or what is known about the hospital (hospitals_repo).
type NetworkFrom = Literal["officer", "hospital"]

PROCESS_CLAIM = "process_claim"


@dataclass(frozen=True)
class NewFile:
    """A file as received: a URL the worker downloads, or bytes already in storage."""

    name: str
    source_url: str | None = None
    sha256: str | None = None
    media_type: str | None = None
    size_bytes: int | None = None
    storage_key: str | None = None


@dataclass(frozen=True)
class NewClaim:
    external_id: str
    policy_number: str
    source: str  # upload, eval_hook or seed
    network: bool | None
    idempotency_key: str
    files: list[NewFile]  # in the order received


@dataclass(frozen=True)
class ClaimRow:
    id: UUID
    external_id: str
    policy_number: str
    network: bool | None
    network_from: NetworkFrom | None  # None: its sender, if anybody
    received_at: datetime
    status: str
    progress: int
    stage: str | None
    result: dict[str, Any] | None
    error: str | None


@dataclass(frozen=True)
class FileRow:
    id: UUID
    position: int
    name: str
    source_url: str | None
    storage_key: str | None


async def create_claim(
    conn: Conn, claim: NewClaim, *, actor: str | None = None, same_for: timedelta | None = None
) -> tuple[UUID, bool]:
    """The claim's id, and False when the same request was already received (idempotency): ever, or
    within `same_for`. `actor` is the person who sent it, if it was one."""
    claim_id = uuid4()
    async with conn.transaction():
        if same_for is not None:  # an older claim gives up the key, so this one is new
            await conn.execute(
                "update claims set idempotency_key = idempotency_key || '/' || id"
                " where idempotency_key = %s and created_at < now() - %s",
                (claim.idempotency_key, same_for),
            )
        cursor = await conn.execute(
            "insert into claims (id, external_id, policy_number, source, network, idempotency_key)"
            " values (%s, %s, %s, %s, %s, %s)"
            " on conflict (idempotency_key) do nothing returning id",
            (claim_id, claim.external_id, claim.policy_number, claim.source, claim.network,
             claim.idempotency_key),
        )  # fmt: skip
        if await cursor.fetchone() is None:
            cursor = await conn.execute(
                "select id from claims where idempotency_key = %s", (claim.idempotency_key,)
            )
            row = await cursor.fetchone()
            assert row is not None
            return UUID(str(row["id"])), False
        names = unique_names([file.name for file in claim.files])
        for position, (file, name) in enumerate(zip(claim.files, names, strict=True)):
            await conn.execute(
                "insert into claim_files (id, claim_id, position, name, source_url, sha256,"
                " media_type, size_bytes, storage_key) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (uuid4(), claim_id, position, name, file.source_url, file.sha256, file.media_type,
                 file.size_bytes, file.storage_key),
            )  # fmt: skip
        payload = {"claim_id": str(claim_id)}
        await enqueue(conn, PROCESS_CLAIM, payload, idempotency_key=_process_key(claim_id))
        await append_event(
            conn, actor=actor or f"system:{claim.source}", event_type="claim_received",
            payload={"files": len(claim.files), "source": claim.source}, claim_id=claim_id,
        )  # fmt: skip
    return claim_id, True


def unique_names(names: list[str]) -> list[str]:
    """Page ids are "<file name>#<page>", so names must be unique within a claim: a repeated name
    gets its position appended ("scan.pdf", "scan.pdf~2")."""
    seen: set[str] = set()
    result: list[str] = []
    for position, name in enumerate(names, start=1):
        unique = name if name not in seen else f"{name}~{position}"
        seen.add(unique)
        result.append(unique)
    return result


async def get_claim(conn: Conn, claim_id: UUID) -> ClaimRow | None:
    cursor = await conn.execute(
        "select id, external_id, policy_number, network, network_from, created_at as received_at,"
        " status, progress, stage, result, error from claims where id = %s",
        (claim_id,),
    )
    row = await cursor.fetchone()
    return ClaimRow(**row) if row else None


async def get_files(conn: Conn, claim_id: UUID) -> list[FileRow]:
    cursor = await conn.execute(
        "select id, position, name, source_url, storage_key from claim_files"
        " where claim_id = %s order by position",
        (claim_id,),
    )
    return [FileRow(**row) for row in await cursor.fetchall()]


async def store_file(
    conn: Conn, file_id: UUID, *, sha256: str, media_type: str, size: int, storage_key: str
) -> None:
    await conn.execute(
        "update claim_files set sha256 = %s, media_type = %s, size_bytes = %s, storage_key = %s"
        " where id = %s",
        (sha256, media_type, size, storage_key, file_id),
    )


async def set_status(
    conn: Conn,
    claim_id: UUID,
    status: str,
    *,
    stage: str | None = None,
    progress: int | None = None,
    error: str | None = None,
) -> None:
    await conn.execute(
        "update claims set status = %s, stage = coalesce(%s, stage),"
        " progress = coalesce(%s, progress), error = %s, updated_at = now() where id = %s",
        (status, stage, progress, error, claim_id),
    )


async def save_outcome(
    conn: Conn,
    claim_id: UUID,
    *,
    facts: dict[str, Any],
    result: dict[str, Any],
    draft: Outcome,
    adjudication_id: UUID | None,
    network: tuple[bool | None, NetworkFrom | None],
) -> None:
    """Resolved facts, the draft and the eval hook result, then `ready`, with an audit event that
    names the adjudication behind the draft decision (none when no ruleset could be chosen)."""
    async with conn.transaction():
        await conn.execute(
            "update claims set facts = %s, result = %s, draft_decision = %s, draft_payable = %s,"
            " draft_reasons = %s, adjudication_id = %s, network = %s, network_from = %s,"
            " status = 'ready', progress = 100, stage = 'done', error = null, updated_at = now()"
            " where id = %s",
            (Jsonb(facts), Jsonb(result), draft.decision.value, draft.payable, list(draft.reasons),
             adjudication_id, *network, claim_id),
        )  # fmt: skip
        await append_event(
            conn, actor="system:worker", event_type="draft_decision",
            payload={"decision": result["decision"], "payable_amount": result["payable_amount"],
                     "fraud_flags": result["fraud_flags"],
                     "adjudication_id": str(adjudication_id) if adjudication_id else None},
            claim_id=claim_id,
        )  # fmt: skip


async def record_stage(
    conn: Conn,
    claim_id: UUID,
    *,
    stage: str,
    attempt: int,
    duration_ms: int,
    detail: str,
    error: str | None = None,
) -> None:
    await conn.execute(
        "insert into stage_runs (claim_id, stage, attempt, started_at, duration_ms, detail, error)"
        " values (%s, %s, %s, now() - make_interval(secs => %s), %s, %s, %s)",
        (claim_id, stage, attempt, duration_ms / 1000, duration_ms, detail, error),
    )


async def open_claim(conn: Conn, claim_id: UUID, *, user_id: UUID, actor: str) -> None:
    """Somebody opened the claim. If it was waiting for a decision, it is now in review with them.
    The audit log says who has seen a claim: once per person in twelve hours, not at every look."""
    async with conn.transaction():
        cursor = await conn.execute(
            "update claims set status = 'in_review', reviewer_id = %s, review_started_at = now(),"
            " updated_at = now() where id = %s and status = 'ready' returning id",
            (user_id, claim_id),
        )
        started = await cursor.fetchone() is not None
        cursor = await conn.execute(
            "select 1 from audit_events where claim_id = %s and actor = %s"
            " and event_type = 'claim_opened' and at > now() - interval '12 hours'",
            (claim_id, actor),
        )
        if started or await cursor.fetchone() is None:
            await append_event(
                conn, actor=actor, event_type="claim_opened", claim_id=claim_id,
                payload={"review_started": started},
            )  # fmt: skip


async def retry_claim(conn: Conn, claim_id: UUID, *, actor: str) -> None:
    """Puts a claim whose processing failed back in the queue. It resumes after its last stage."""
    async with conn.transaction():
        cursor = await conn.execute(
            "update claims set status = 'received', error = null, updated_at = now()"
            " where id = %s and status = 'failed' returning id",
            (claim_id,),
        )
        if await cursor.fetchone() is None:
            raise NotFailedError("only a failed claim can be processed again")
        await requeue(conn, _process_key(claim_id))
        await append_event(
            conn, actor=actor, event_type="retry_requested", claim_id=claim_id, payload={}
        )


async def work_out_again(
    conn: Conn,
    claim_id: UUID,
    *,
    network: tuple[bool | None, NetworkFrom | None],
    first: bool = False,
) -> bool:
    """Takes back the draft of a claim that waits for a decision, and queues the claim with what is
    now said about its hospital. Its pages have been read, so that part is not done again. False,
    and nothing changes, when the job that made the draft has not ended yet."""
    if not await requeue(conn, _process_key(claim_id), first=first):
        return False
    await conn.execute(
        "update claims set network = %s, network_from = %s, status = 'received', progress = 0,"
        " stage = null, result = null, draft_decision = null, draft_payable = null,"
        " draft_reasons = '{}', adjudication_id = null, updated_at = now() where id = %s",
        (*network, claim_id),
    )
    return True


def _process_key(claim_id: UUID) -> str:
    return f"process:{claim_id}"
