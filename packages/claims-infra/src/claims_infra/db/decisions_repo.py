"""What officers decided, and its delivery to the insurer's core system (ADR-0010).

A decision, the job that delivers it, the claim's status and the audit event are written in one
transaction: a decision is never saved without being sent, nor sent without being saved. Every
write locks the claim first, so two decisions on one claim happen one after the other.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from psycopg import AsyncConnection

from claims_core.contract import Decision, FraudFlag
from claims_core.review import Kind, ReasonCode
from claims_core.submission import Receipt, Submission
from claims_infra.db.audit import append_event
from claims_infra.db.claims_repo import set_status
from claims_infra.errors import NotDecidableError
from claims_infra.queue import enqueue, requeue

type Conn = AsyncConnection[dict[str, Any]]

PUSH_DECISION = "push_decision"
# At most ten minutes apart (the queue's cap), these last about a day on average: longer than an
# outage of the core should. Then the job is dead and `make reconcile` can send it again.
PUSH_ATTEMPTS = 300
DECIDABLE = ("ready", "in_review", "decided", "synced", "sync_retrying")
SYNC = "system:core-sync"  # the audit log's name for the process that talks to the core


@dataclass(frozen=True)
class NewDecision:
    claim_id: UUID
    actor: str  # user:<id>
    decision: Decision
    payable: Decimal
    reason: str  # sent to the core as Remarks
    kind: Kind  # how it compares with the draft
    reason_code: ReasonCode | None = None
    checked_flags: tuple[FraudFlag, ...] = ()  # the fraud flags the officer said they checked


@dataclass(frozen=True)
class SentDecision:
    """A claim's current decision whose delivery has ended, confirmed or given up."""

    id: UUID
    claim_id: UUID
    external_id: str
    payable: Decimal
    core_reference: str | None
    earlier: list[str]  # the core's references for the claim's decisions that this one replaced


async def record_decision(conn: Conn, new: NewDecision) -> UUID:
    decision_id = uuid4()
    async with conn.transaction():
        claim = await lock_claim(conn, new.claim_id)
        await conn.execute(
            "update decisions set superseded = true where external_id = %s and not superseded",
            (claim["external_id"],),
        )
        await conn.execute(
            "insert into decisions (id, claim_id, external_id, adjudication_id, actor, decision,"
            " payable, reason, kind, reason_code)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (decision_id, new.claim_id, claim["external_id"], claim["adjudication_id"], new.actor,
             new.decision.value, new.payable, new.reason, new.kind.value, new.reason_code),
        )  # fmt: skip
        await set_status(conn, new.claim_id, "decided")
        await enqueue(
            conn,
            PUSH_DECISION,
            {"claim_id": str(new.claim_id), "decision_id": str(decision_id)},
            idempotency_key=_push_key(decision_id),
            max_attempts=PUSH_ATTEMPTS,
        )
        await append_event(
            conn, actor=new.actor, event_type="decided", claim_id=new.claim_id,
            payload={"decision_id": str(decision_id), "decision": new.decision.value,
                     "payable": str(new.payable), "reason": new.reason, "kind": new.kind.value,
                     "reason_code": new.reason_code, "checked_flags": list(new.checked_flags),
                     "adjudication_id": _text(claim["adjudication_id"])},
        )  # fmt: skip
    return decision_id


async def lock_claim(conn: Conn, claim_id: UUID) -> dict[str, Any]:
    """A claim that can be decided, locked until the transaction ends. The core knows a claim by its
    id alone, so every copy received under that id is locked with it. `no key`: events about the
    claim can still be written, or their writer and this one could wait for each other."""
    cursor = await conn.execute(
        "select id, external_id, status, adjudication_id from claims where external_id ="
        " (select external_id from claims where id = %s) order by id for no key update",
        (claim_id,),
    )
    claim = next((row for row in await cursor.fetchall() if row["id"] == claim_id), None)
    if claim is None or claim["status"] not in DECIDABLE:
        raise NotDecidableError("no draft to decide on")
    return claim


async def undelivered(conn: Conn, decision_id: UUID) -> Submission | None:
    """What to send, or None when the core has confirmed it or a later decision has replaced it."""
    cursor = await conn.execute(
        "select external_id, decision, payable, reason from decisions"
        " where id = %s and core_reference is null and not superseded",
        (decision_id,),
    )
    row = await cursor.fetchone()
    if row is None:
        return None
    return Submission(row["external_id"], Decision(row["decision"]), row["payable"], row["reason"],
                      request_id=str(decision_id))  # fmt: skip


async def mark_waiting(conn: Conn, decision_id: UUID, error: str) -> None:
    """The core did not take the decision this time; the claim shows it is still being sent."""
    async with conn.transaction():
        claim_id, current = await _lock_claim(conn, decision_id)
        if current:
            await set_status(conn, claim_id, "sync_retrying", error=error[:500])


async def mark_delivered(conn: Conn, decision_id: UUID, receipt: Receipt) -> None:
    async with conn.transaction():
        claim_id, current = await _lock_claim(conn, decision_id)
        await conn.execute(
            "update decisions set core_reference = %s, core_status = %s, delivered_at = now()"
            " where id = %s",
            (receipt.reference, receipt.status, decision_id),
        )
        if current:  # else a later decision is on its way, and the claim waits for that one
            await set_status(conn, claim_id, "synced")
        await append_event(
            conn, actor=SYNC, event_type="core_confirmed", claim_id=claim_id,
            payload={"decision_id": str(decision_id), "reference": receipt.reference,
                     "status": receipt.status},
        )  # fmt: skip


async def sent_decisions(conn: Conn, *, days: int) -> list[SentDecision]:
    """Oldest first. Decisions still being sent are left out: their job is not over."""
    cursor = await conn.execute(
        "select d.id, d.claim_id, d.external_id, d.payable, d.core_reference,"
        " array(select e.core_reference from decisions e where e.external_id = d.external_id"
        "       and e.superseded and e.core_reference is not null) as earlier"
        " from decisions d join jobs j on j.idempotency_key = 'push:' || d.id"
        " where not d.superseded and j.status in ('done', 'dead')"
        " and d.decided_at > now() - make_interval(days => %s) order by d.decided_at",
        (days,),
    )
    return [SentDecision(**row) for row in await cursor.fetchall()]


async def send_again(conn: Conn, decision_id: UUID, why: str) -> None:
    """The core does not have the decision: its job goes back in the queue, with the same request
    id, so the core still ends up with one submission."""
    async with conn.transaction():
        claim_id, current = await _lock_claim(conn, decision_id)
        if not current:
            return  # an officer has replaced it in the meantime
        await conn.execute(
            "update decisions set core_reference = null, core_status = null, delivered_at = null"
            " where id = %s",
            (decision_id,),
        )
        await requeue(conn, _push_key(decision_id))
        await set_status(conn, claim_id, "sync_retrying", error=why)


async def _lock_claim(conn: Conn, decision_id: UUID) -> tuple[UUID, bool]:
    """The decision's claim, locked, and whether the decision is still the claim's current one."""
    await conn.execute(
        "select 1 from claims where id = (select claim_id from decisions where id = %s)"
        " for no key update",
        (decision_id,),
    )
    cursor = await conn.execute(
        "select claim_id, superseded from decisions where id = %s", (decision_id,)
    )
    row = await cursor.fetchone()
    assert row is not None, "decisions are never deleted"
    return row["claim_id"], not row["superseded"]


def _text(value: UUID | None) -> str | None:
    return str(value) if value else None


def _push_key(decision_id: UUID) -> str:
    return f"push:{decision_id}"
