"""The officers' work list: which claims wait for a decision, are on their way, or are decided."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

from claims_core.contract import ClaimType, Decision

type Conn = AsyncConnection[dict[str, Any]]


class View(StrEnum):
    OPEN = "open"
    PROCESSING = "processing"
    DECIDED = "decided"


STATUSES = {
    View.OPEN: ["ready", "in_review"],
    View.PROCESSING: ["received", "processing", "failed"],
    View.DECIDED: ["decided", "synced", "sync_retrying"],
}
_ORDER = {
    View.OPEN: " order by c.created_at, c.id",  # whoever has waited longest comes first
    View.PROCESSING: " order by (c.status = 'failed') desc, c.created_at, c.id",
    View.DECIDED: " order by d.decided_at desc nulls last, c.id",
}

_ROWS = """
select c.id, c.external_id, c.policy_number, c.claim_type, c.status, c.progress, c.stage, c.error,
       c.created_at as received_at, c.facts #>> '{fields,patient_name,value}' as patient,
       c.draft_decision, c.draft_payable,
       coalesce(a.billed, (c.facts #>> '{fields,total_billed,value}')::numeric) as billed,
       array(select distinct s.code from fraud_signals s where s.claim_id = c.id
              order by s.code) as flags,
       r.name as reviewer, d.decision, d.payable, d.decided_at, u.name as decided_by,
       count(*) over () as total
  from claims c
  left join adjudications a on a.id = c.adjudication_id
  left join users r on r.id = c.reviewer_id
  left join lateral (select * from decisions where claim_id = c.id
                      order by decided_at desc limit 1) d on true
  left join users u on d.actor = 'user:' || u.id
 where c.status = any(%(statuses)s)
   and (%(draft)s::text is null or c.draft_decision = %(draft)s)
   and (not %(flagged)s or exists (select 1 from fraud_signals s where s.claim_id = c.id))
   and position(lower(%(search)s) in lower(c.external_id)) > 0
"""


@dataclass(frozen=True)
class QueueRow:
    id: UUID
    external_id: str
    policy_number: str
    claim_type: ClaimType | None
    status: str
    progress: int
    stage: str | None
    error: str | None
    received_at: datetime
    patient: str | None
    draft_decision: Decision | None
    draft_payable: Decimal | None
    billed: Decimal | None
    flags: list[str]
    reviewer: str | None  # who has it open
    decision: Decision | None
    payable: Decimal | None
    decided_at: datetime | None
    decided_by: str | None


@dataclass(frozen=True)
class QueueFilter:
    view: View = View.OPEN
    search: str = ""  # part of a claim id
    draft: Decision | None = None
    flagged: bool = False  # only claims with a fraud flag


async def list_claims(
    conn: Conn, wanted: QueueFilter, *, limit: int, offset: int
) -> tuple[list[QueueRow], int]:
    """One page of claims, and how many match in all."""
    cursor = await conn.execute(
        _ROWS + _ORDER[wanted.view] + " limit %(limit)s offset %(offset)s",
        {"statuses": STATUSES[wanted.view], "draft": wanted.draft, "flagged": wanted.flagged,
         "search": wanted.search.strip(), "limit": limit, "offset": offset},
    )  # fmt: skip
    rows = await cursor.fetchall()
    total = rows[0]["total"] if rows else 0
    return [QueueRow(**{k: v for k, v in row.items() if k != "total"}) for row in rows], total


async def count_claims(conn: Conn) -> dict[View, int]:
    cursor = await conn.execute("select status, count(*) as claims from claims group by status")
    by_status = {row["status"]: row["claims"] for row in await cursor.fetchall()}
    return {view: sum(by_status.get(s, 0) for s in statuses) for view, statuses in STATUSES.items()}
