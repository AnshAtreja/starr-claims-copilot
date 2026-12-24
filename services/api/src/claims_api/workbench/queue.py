"""The work list."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from claims_api.runtime import RuntimeDep
from claims_api.workbench.auth import current_user
from claims_api.workbench.claim_dto import FromRow
from claims_core.contract import ClaimType, Decision, FraudFlag
from claims_infra.db.queue_view import QueueFilter, View, count_claims, list_claims

PAGE_SIZE = 50


class QueueItem(FromRow):
    id: UUID
    external_id: str
    policy_number: str
    claim_type: ClaimType | None
    patient: str | None
    status: str
    progress: int
    stage: str | None
    error: str | None
    received_at: datetime
    draft_decision: Decision | None
    draft_payable: Decimal | None
    billed: Decimal | None
    flags: list[FraudFlag]
    reviewer: str | None
    decision: Decision | None
    payable: Decimal | None
    decided_at: datetime | None
    decided_by: str | None
    late: bool = False  # it has waited longer than the target


class Queue(BaseModel):
    items: list[QueueItem]
    total: int  # that match, over all pages
    page_size: int
    counts: dict[View, int]  # claims in each view, whatever the filter


router = APIRouter(prefix="/api/claims", tags=["claims"], dependencies=[Depends(current_user)])


@router.get("")
async def queue(
    runtime: RuntimeDep,
    view: View = View.OPEN,
    search: Annotated[str, Query(max_length=64)] = "",
    draft: Decision | None = None,
    flagged: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
) -> Queue:
    """`search` looks at claim ids only: addresses end up in logs, where names and policy numbers
    must not."""
    wanted = QueueFilter(view, search, draft, flagged)
    async with runtime.pool.connection() as conn:
        rows, total = await list_claims(
            conn, wanted, limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE
        )
        counts = await count_claims(conn)
    due = datetime.now(UTC) - timedelta(days=runtime.settings.turnaround_target_days)
    items = [QueueItem.model_validate(row) for row in rows]
    for item in items:
        item.late = view is not View.DECIDED and item.received_at < due
    return Queue(items=items, total=total, page_size=PAGE_SIZE, counts=counts)
