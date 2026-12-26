"""How the pilot is doing, and whether the audit trail is whole."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from claims_api.runtime import RuntimeDep
from claims_api.workbench.auth import CurrentUser, current_user
from claims_api.workbench.claim_dto import FromRow
from claims_core.contract import Decision, FraudFlag
from claims_core.review import Kind, ReasonCode, Role
from claims_infra.db.audit import count_events, verify_chain
from claims_infra.db.metrics_view import measure


class Period(FromRow):
    """The numbers that a target is set for."""

    decided: int
    mine: int  # of these, decided by whoever asks
    in_time: int
    decided_by_kind: dict[Kind, int]
    turnaround_s: float | None
    cost_per_claim_inr: Decimal | None


class ClaimRef(FromRow):
    id: UUID
    external_id: str


class Outcome(FromRow):
    decision: Decision | None  # null for all of them together, which come last
    claims: int
    billed: Decimal
    payable: Decimal | None  # null for a query, on which nothing is paid


class FlagCount(FromRow):
    code: FraudFlag
    claims: int
    rejected: int
    paid: int
    open: int  # not decided yet, or sent back with a query


class Day(FromRow):
    day: date
    received: int
    decided: int


class Metrics(Period):
    before: Period  # as many days, right before these
    mine_today: int  # claims that whoever asks has decided since midnight in India
    waiting: int  # now, as are the next six
    oldest: datetime | None
    late: int
    due_soon: int  # not late yet, but within a day
    failed: int
    undelivered: int
    undelivered_claims: list[ClaimRef]  # the first few
    received: int
    drafted: int
    queries: int
    flagged: int
    outcomes: list[Outcome]
    flags: list[FlagCount]
    reasons: dict[ReasonCode, int]
    daily: list[Day]


class PilotMetrics(Metrics):
    days: int
    turnaround_target_days: int


class AuditCheck(BaseModel):
    events: int
    first_broken: int | None  # the id of the first event that was changed; null: none was


router = APIRouter(prefix="/api", tags=["pilot"], dependencies=[Depends(current_user)])


@router.get("/metrics")
async def metrics(
    runtime: RuntimeDep, user: CurrentUser, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> PilotMetrics:
    allowed, rate = runtime.settings.turnaround_target_days, runtime.settings.usd_inr_rate
    async with runtime.pool.connection() as conn:
        found = await measure(
            conn, actor=user.actor, days=days, target_days=allowed, usd_inr_rate=rate
        )
    metrics = Metrics.model_validate(found)
    return PilotMetrics(**metrics.model_dump(), days=days, turnaround_target_days=allowed)


@router.get("/audit/check")
async def check_audit_trail(runtime: RuntimeDep, user: CurrentUser) -> AuditCheck:
    """Recomputes every hash in the audit log."""
    if user.role is not Role.SUPERVISOR:
        raise HTTPException(403, "Only a supervisor can check the audit trail")
    async with runtime.pool.connection() as conn:
        return AuditCheck(events=await count_events(conn), first_broken=await verify_chain(conn))
