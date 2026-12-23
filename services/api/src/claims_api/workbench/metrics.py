"""How the pilot is doing, and whether the audit trail is whole."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from claims_api.runtime import RuntimeDep
from claims_api.workbench.auth import CurrentUser, current_user
from claims_api.workbench.claim_dto import FromRow
from claims_core.review import Kind, ReasonCode, Role
from claims_infra.db.audit import count_events, verify_chain
from claims_infra.db.metrics_view import measure

PAISA = Decimal("0.01")


class Day(FromRow):
    day: date
    received: int
    decided: int


class Metrics(FromRow):
    received: int
    drafted: int
    queries: int
    flagged: int
    waiting: int
    oldest: datetime | None
    late: int
    decided: int
    decided_by_kind: dict[Kind, int]
    turnaround_s: float | None
    slowest_s: float | None
    handling_s: float | None
    processing_s: float | None
    reasons: dict[ReasonCode, int]
    daily: list[Day]


class PilotMetrics(Metrics):
    days: int
    turnaround_target_days: int
    cost_per_claim_inr: Decimal | None


class AuditCheck(BaseModel):
    events: int
    first_broken: int | None  # the id of the first event that was changed; null: none was


router = APIRouter(prefix="/api", tags=["pilot"], dependencies=[Depends(current_user)])


@router.get("/metrics")
async def metrics(
    runtime: RuntimeDep, days: Annotated[int, Query(ge=1, le=365)] = 30
) -> PilotMetrics:
    target_days = runtime.settings.turnaround_target_days
    async with runtime.pool.connection() as conn:
        found = await measure(conn, days=days, target_days=target_days)
    cost = found.cost_usd * runtime.settings.usd_inr_rate
    each = (cost / found.drafted).quantize(PAISA) if found.drafted else None
    return PilotMetrics(**Metrics.model_validate(found).model_dump(), days=days,
                        turnaround_target_days=target_days, cost_per_claim_inr=each)  # fmt: skip


@router.get("/audit/check")
async def check_audit_trail(runtime: RuntimeDep, user: CurrentUser) -> AuditCheck:
    """Recomputes every hash in the audit log."""
    if user.role is not Role.SUPERVISOR:
        raise HTTPException(403, "Only a supervisor can check the audit trail")
    async with runtime.pool.connection() as conn:
        return AuditCheck(events=await count_events(conn), first_broken=await verify_chain(conn))
