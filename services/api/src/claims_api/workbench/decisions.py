"""An officer decides a claim. The rules on what they may decide are in claims_core.review; here
the decision is measured against what is in the database, locked, and saved."""

from decimal import Decimal
from uuid import UUID

import structlog
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from claims_api.runtime import Runtime, RuntimeDep
from claims_api.workbench.auth import CurrentUser
from claims_core.contract import FraudFlag
from claims_core.review import Action, Choice, NotAllowedError, ReasonCode, review
from claims_infra.db.decisions_repo import NewDecision, record_decision
from claims_infra.db.drafts_repo import lock_draft
from claims_infra.db.users_repo import User
from claims_infra.errors import NotDecidableError, StaleDecisionError, StaleDraftError

log = structlog.get_logger()


class DecisionRequest(BaseModel):
    action: Action
    amount: Decimal | None = Field(default=None, max_digits=12)  # rupees, when paying
    reason: str = Field(default="", max_length=500)
    reason_code: ReasonCode | None = None
    checked_flags: list[FraudFlag] = []
    # What the officer saw: the calculation behind the draft, and the decision that this one
    # replaces. Null when there was none.
    adjudication_id: UUID | None = None
    replaces: UUID | None = None


class Decided(BaseModel):
    id: UUID


router = APIRouter(prefix="/api/claims/{claim_id}/decisions", tags=["claims"])


@router.post("", status_code=201)
async def decide(
    claim_id: UUID, body: DecisionRequest, runtime: RuntimeDep, user: CurrentUser
) -> Decided:
    try:
        decision_id = await _decide(claim_id, body, runtime, user)
    except NotDecidableError as exc:
        raise HTTPException(409, "This claim has no draft to decide on yet") from exc
    except StaleDraftError as exc:
        message = "The draft has changed since you opened the claim. Look at it again."
        raise HTTPException(409, message) from exc
    except StaleDecisionError as exc:
        raise HTTPException(409, "Somebody has just decided this claim. Look at it again.") from exc
    except NotAllowedError as exc:  # in the shape of FastAPI's own validation errors
        problems = [{"type": "not_allowed", "loc": ["body", refusal.field], "msg": refusal.message}
                    for refusal in exc.refusals]  # fmt: skip
        raise HTTPException(422, problems) from exc
    log.info("claim_decided", claim_id=str(claim_id), decision_id=str(decision_id))
    return Decided(id=decision_id)


async def _decide(claim_id: UUID, body: DecisionRequest, runtime: Runtime, user: User) -> UUID:
    choice = Choice(body.action, body.amount, body.reason, body.reason_code,
                    frozenset(body.checked_flags))  # fmt: skip
    async with runtime.pool.connection() as conn, conn.transaction():
        draft, current = await lock_draft(
            conn, claim_id, runtime.rulebook, seen=body.adjudication_id
        )
        if (current.id if current else None) != body.replaces:
            raise StaleDecisionError("the officer saw another decision, or none")
        ruling = review(
            draft, choice, role=user.role, limit=runtime.settings.officer_limit_inr,
            current=(current.decision, current.payable) if current else None,
        )  # fmt: skip
        return await record_decision(conn, NewDecision(
            claim_id, user.actor, ruling.decision, ruling.payable, ruling.remarks, ruling.kind,
            ruling.reason_code, draft.flags,
        ))  # fmt: skip
