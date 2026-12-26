"""One claim: what it says and where, its pages, its history, and processing it again."""

import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StringConstraints

from claims_api.runtime import RuntimeDep
from claims_api.workbench.auth import CurrentUser, current_user
from claims_api.workbench.claim_detail import claim_detail, unanswered
from claims_api.workbench.claim_dto import AuditEntry, ClaimDetail, History
from claims_infra.db.audit import claim_events
from claims_infra.db.claim_view import find_page_image, load_claim_record
from claims_infra.db.claims_repo import get_claim, open_claim
from claims_infra.db.deleted_claims import delete_claim, restore_claim
from claims_infra.db.hospitals_repo import set_network
from claims_infra.db.queue_view import STATUSES, View
from claims_infra.db.read_again import read_again, retry_claim
from claims_infra.documents.render import to_jpeg
from claims_infra.errors import (
    NotDeletableError,
    NotDeletedError,
    NotFailedError,
    NotWaitingError,
)

# A page's image never changes. "private": never kept by a shared cache such as a CDN.
IMAGE_HEADERS = {"Cache-Control": "private, max-age=3600"}
ENTRIES = 10  # of the history at a time

router = APIRouter(
    prefix="/api/claims/{claim_id}", tags=["claims"], dependencies=[Depends(current_user)]
)


class NetworkAnswer(BaseModel):
    network: bool


class Deletion(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


@router.get("")
async def claim(claim_id: UUID, runtime: RuntimeDep) -> ClaimDetail:
    async with runtime.pool.connection() as conn:
        record = await load_claim_record(conn, claim_id)
    if record is None:
        raise _unknown_claim()
    return claim_detail(record, runtime.rulebook)


@router.post("/open", status_code=204)
async def opened(claim_id: UUID, runtime: RuntimeDep, user: CurrentUser) -> None:
    """The officer has the claim on their screen; if it was waiting, it is in review with them."""
    async with runtime.pool.connection() as conn:
        if await get_claim(conn, claim_id) is None:
            raise _unknown_claim()
        await open_claim(conn, claim_id, user_id=user.id, actor=user.actor)


@router.post("/retry", status_code=204)
async def retry(claim_id: UUID, runtime: RuntimeDep, user: CurrentUser) -> None:
    """Has the claim read again: after it failed, or when the AI service or the core system did not
    answer for it."""
    async with runtime.pool.connection() as conn:
        record = await load_claim_record(conn, claim_id)
        if record is None:
            raise _unknown_claim()
        waits = record.claim["status"] in STATUSES[View.OPEN]
        again = read_again if waits and unanswered(record) else retry_claim
        try:
            await again(conn, claim_id, actor=user.actor)
        except (NotFailedError, NotWaitingError) as exc:
            raise HTTPException(409, "There is no reason to read this claim again") from exc


@router.put("/network", status_code=204)
async def answer_network(
    claim_id: UUID, body: NetworkAnswer, runtime: RuntimeDep, user: CurrentUser
) -> None:
    """The officer says whether the claim's hospital is in the network. The amount may depend on it,
    so the claim goes back to the worker, which works out a new draft within seconds."""
    async with runtime.pool.connection() as conn:
        try:
            await set_network(conn, claim_id, network=body.network, actor=user.actor)
        except NotWaitingError as exc:
            message = "This can only be changed while the claim waits for a decision"
            raise HTTPException(409, message) from exc


@router.post("/delete", status_code=204)
async def delete(claim_id: UUID, body: Deletion, runtime: RuntimeDep, user: CurrentUser) -> None:
    """Takes the claim out of every list. Nothing is erased, so it can be brought back."""
    async with runtime.pool.connection() as conn:
        try:
            await delete_claim(conn, claim_id, reason=body.reason, actor=user.actor)
        except NotDeletableError as exc:
            message = "A claim that was decided, or is being read, cannot be deleted"
            raise HTTPException(409, message) from exc


@router.post("/restore", status_code=204)
async def restore(claim_id: UUID, runtime: RuntimeDep, user: CurrentUser) -> None:
    async with runtime.pool.connection() as conn:
        try:
            await restore_claim(conn, claim_id, actor=user.actor)
        except NotDeletedError as exc:
            raise HTTPException(409, "This claim is not deleted") from exc


@router.get("/audit")
async def history(claim_id: UUID, runtime: RuntimeDep, before: int | None = None) -> History:
    """What happened to the claim, the latest first, a few entries at a time. `before` is the id of
    the last one that is already there."""
    async with runtime.pool.connection() as conn:
        events = await claim_events(conn, claim_id, before=before, limit=ENTRIES + 1)
    return History(
        entries=[AuditEntry.model_validate(event) for event in events[:ENTRIES]],
        has_earlier=len(events) > ENTRIES,
    )


@router.get(
    "/pages/{page_id}/image",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
)
async def page_image(claim_id: UUID, page_id: UUID, runtime: RuntimeDep) -> Response:
    """The page as it was read, straightened: the boxes fit this image. As a JPEG it is about a
    fifth of the stored PNG, which matters over an office connection."""
    async with runtime.pool.connection() as conn:
        key = await find_page_image(conn, claim_id, page_id)
    if key is None:
        raise HTTPException(404, "There is no such page")
    jpeg = await asyncio.to_thread(to_jpeg, await runtime.storage.get(key), 80)
    return Response(jpeg, media_type="image/jpeg", headers=IMAGE_HEADERS)


def _unknown_claim() -> HTTPException:
    """A new one each time: Python would keep every traceback of an exception raised again."""
    return HTTPException(404, "There is no such claim")
