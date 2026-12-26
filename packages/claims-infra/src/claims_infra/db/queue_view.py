"""The officers' work list: which claims wait for a decision, are on their way, are decided,
or were deleted.

A list picks the claims of its page first and looks up the rest for those alone, so it takes as long
after a year of claims as on the first day.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, LiteralString
from uuid import UUID

from psycopg import AsyncConnection

from claims_core.contract import ClaimType, Decision

type Conn = AsyncConnection[dict[str, Any]]


class View(StrEnum):
    OPEN = "open"
    PROCESSING = "processing"
    DECIDED = "decided"
    DELETED = "deleted"


STATUSES = {
    View.OPEN: ["ready", "in_review"],
    View.PROCESSING: ["received", "processing", "failed"],
    View.DECIDED: ["decided", "synced", "sync_retrying"],
    View.DELETED: ["deleted"],
}
_ORDER = {
    View.OPEN: " order by c.created_at, c.id",  # whoever has waited longest comes first
    View.PROCESSING: " order by (c.status = 'failed') desc, c.created_at, c.id",
    View.DECIDED: " order by d.decided_at desc, c.id",
    View.DELETED: " order by c.created_at desc, c.id",
}
_LAST_DECISION = """
  join decisions d on d.claim_id = c.id and not exists (
       select 1 from decisions later where later.claim_id = d.claim_id
          and (later.decided_at, later.id) > (d.decided_at, d.id))
"""

# Once a claim that could not be read has been sent again, nothing is left to do about the first.
SENT_AGAIN = """
  (c.status = 'failed' and exists (
       select 1 from claims later where later.external_id = c.external_id
          and later.created_at > c.created_at and later.status <> 'deleted'))
"""

_ROWS = """
select c.id, c.external_id, c.policy_number, c.claim_type, c.status, c.progress, c.stage,
       c.created_at as received_at, c.facts #>> '{fields,patient_name,value}' as patient,
       c.draft_decision, c.draft_payable,
       coalesce(a.billed, (c.facts #>> '{fields,total_billed,value}')::numeric) as billed,
       array(select distinct s.code from fraud_signals s where s.claim_id = c.id
              order by s.code) as flags,
       r.name as reviewer, d.decision, d.payable, d.decided_at, u.name as decided_by,
       coalesce(j.status = 'dead', false) as given_up
  from page join claims c using (id)
  left join adjudications a on a.id = c.adjudication_id
  left join users r on r.id = c.reviewer_id
  left join lateral (select * from decisions where claim_id = c.id
                      order by decided_at desc, id desc limit 1) d on true
  left join users u on d.actor = 'user:' || u.id
  left join jobs j on j.idempotency_key = 'push:' || d.id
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
    given_up: bool  # the core does not have the decision, and it is not sent again by itself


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
    values = {
        "statuses": STATUSES[wanted.view], "draft": wanted.draft, "search": wanted.search.strip(),
        "limit": limit, "offset": offset,
    }  # fmt: skip
    found = f"from claims c where c.status = any(%(statuses)s){narrowed(wanted)}"
    cursor = await conn.execute(_page(wanted.view, found, bool(values["search"])), values)
    rows = [QueueRow(**row) for row in await cursor.fetchall()]
    counted = await (await conn.execute(f"select count(*) as total {found}", values)).fetchone()
    assert counted is not None, "a count is always one row"
    return rows, counted["total"]


def narrowed(wanted: QueueFilter) -> LiteralString:
    """What the filter asks of a claim `c`, besides its status."""
    conditions: LiteralString = f" and not {SENT_AGAIN}" if wanted.view is View.PROCESSING else ""
    if wanted.draft:
        conditions += " and c.draft_decision = %(draft)s"
    if wanted.flagged:
        conditions += " and exists (select 1 from fraud_signals s where s.claim_id = c.id)"
    if wanted.search.strip():
        conditions += " and position(lower(%(search)s) in lower(c.external_id)) > 0"
    return conditions


def _page(view: View, found: LiteralString, searched: bool) -> LiteralString:
    """The claims of the page, and then all about them. `materialized` makes Postgres find what
    matches before it sorts. It cannot know that few claims do, and would look for them through a
    year of claims in the order of the list. That is right only where most of them match: in the
    list of what was decided, too long to sort, of which the latest are wanted."""
    decided, order = view is View.DECIDED, _ORDER[view]
    first = "" if decided and not searched else "materialized"
    return (
        f"with found as {first} (select c.id, c.status, c.created_at {found}),"
        f" page as (select c.id from found c {_LAST_DECISION if decided else ''} {order}"
        f"          limit %(limit)s offset %(offset)s) {_ROWS} {order}"
    )


async def count_claims(conn: Conn) -> dict[View, int]:
    cursor = await conn.execute(
        f"select status, count(*) as claims from claims c where not {SENT_AGAIN} group by status"
    )
    by_status = {row["status"]: row["claims"] for row in await cursor.fetchall()}
    return {view: sum(by_status.get(s, 0) for s in statuses) for view, statuses in STATUSES.items()}
