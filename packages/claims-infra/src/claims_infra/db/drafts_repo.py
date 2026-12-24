"""The draft a decision is made on, as the decision rules read it (claims_core.review)."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

from claims_core.contract import Decision, FraudFlag
from claims_core.policy import RuleBook
from claims_core.review import Draft
from claims_infra.db.decisions_repo import lock_claim
from claims_infra.errors import StaleDraftError

type Conn = AsyncConnection[dict[str, Any]]

PAID_IN_FULL = Decimal(100)  # what `approve` means when no ruleset says how much is enough

_DRAFT = """
select c.draft_decision, c.draft_payable, c.draft_reasons, a.ruleset_version, a.billed,
       (c.facts #>> '{fields,total_billed,value}')::numeric as total,
       exists (select 1 from adjudication_lines l
                where l.adjudication_id = c.adjudication_id and l.billed is null) as unread_line,
       array(select s.code from fraud_signals s where s.claim_id = c.id order by s.position)
           as flags
  from claims c left join adjudications a on a.id = c.adjudication_id
 where c.id = %s
"""


@dataclass(frozen=True)
class CurrentDecision:
    """The decision that stands for a claim: the core has it, or is about to."""

    id: UUID
    decision: Decision
    payable: Decimal


async def lock_draft(
    conn: Conn, claim_id: UUID, rulebook: RuleBook, *, seen: UUID | None = None
) -> tuple[Draft, CurrentDecision | None]:
    """Until the transaction ends nobody else can decide this claim, so what is read here still
    holds when the decision is saved. `seen` is the calculation the officer had on the screen."""
    claim = await lock_claim(conn, claim_id)
    if seen is not None and seen != claim["adjudication_id"]:
        raise StaleDraftError("the claim has been worked out again")
    cursor = await conn.execute(_DRAFT, (claim_id,))
    row = await cursor.fetchone()
    assert row is not None, "the claim is locked"
    ruleset = rulebook.version(row["ruleset_version"]) if row["ruleset_version"] else None
    billed = row["billed"] if row["billed"] is not None else row["total"]
    draft = Draft(
        Decision(row["draft_decision"]),
        row["draft_payable"],
        billed=billed if billed is not None else Decimal(0),
        approve_min_percent=ruleset.decision.approve_min_percent if ruleset else PAID_IN_FULL,
        reasons=tuple(row["draft_reasons"]),
        flags=tuple(FraudFlag(code) for code in dict.fromkeys(row["flags"])),
        unread=row["unread_line"] or billed is None,
    )
    return draft, await _current(conn, claim["external_id"])


async def _current(conn: Conn, external_id: str) -> CurrentDecision | None:
    cursor = await conn.execute(
        "select id, decision, payable from decisions where external_id = %s and not superseded",
        (external_id,),
    )
    row = await cursor.fetchone()
    return CurrentDecision(row["id"], Decision(row["decision"]), row["payable"]) if row else None
