"""The eval hook (ARCHITECTURE.md section 10): the automated tests submit claims here and poll the
status URL. Enabled only when EVAL_HOOK_ENABLED=true; otherwise both routes answer 404."""

from contextlib import suppress
from datetime import timedelta
from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException

from claims_api.eval_dto import EvalClaimAccepted, EvalClaimRequest, EvalClaimStatus, EvalResult
from claims_api.eval_files import request_key, to_new_files
from claims_api.files import FileRefError, check_room
from claims_api.runtime import RuntimeDep
from claims_core.contract import EvalStatus
from claims_core.eval_result import eval_status
from claims_infra.db.claims_repo import NewClaim, create_claim, get_claim
from claims_infra.db.read_again import retry_claim
from claims_infra.errors import NotFailedError

log = structlog.get_logger()

# A client that got no answer sends its request again within seconds: that is the same claim. Later
# it is a new one, because the rules may have changed since.
SAME_REQUEST = timedelta(minutes=5)


def require_eval_hook(runtime: RuntimeDep) -> None:
    if not runtime.settings.eval_hook_enabled:
        raise HTTPException(status_code=404, detail="Not Found")


router = APIRouter(
    prefix="/api/eval", tags=["eval hook"], dependencies=[Depends(require_eval_hook)]
)


@router.post("/claims")
async def submit_claim(body: EvalClaimRequest, runtime: RuntimeDep) -> EvalClaimAccepted:
    """Queues the claim and answers at once (200; the brief names no code and every client accepts
    200). The same request sent again soon returns the same status URL, and a claim that had failed
    is then tried again."""
    settings = runtime.settings
    check_room(runtime.storage)
    if len(body.files) > settings.claim_max_files:
        raise HTTPException(422, f"at most {settings.claim_max_files} files per claim")
    max_bytes = settings.claim_max_file_mb * 1024 * 1024
    try:
        files = await to_new_files(body.files, runtime.storage, max_bytes=max_bytes)
    except FileRefError as exc:
        raise HTTPException(422, str(exc)) from exc
    claim = NewClaim(
        external_id=body.claim_id,
        policy_number=body.policy_number,
        source="eval_hook",
        network=body.network,
        idempotency_key=request_key(body, files),
        files=files,
    )
    async with runtime.pool.connection() as conn:
        claim_id, created = await create_claim(conn, claim, same_for=SAME_REQUEST)
        if not created:
            with suppress(NotFailedError):
                await retry_claim(conn, claim_id, actor="system:eval_hook")
    log.info("eval_claim_received", claim_id=str(claim_id), created=created, files=len(files))
    base = settings.public_base_url.rstrip("/")
    return EvalClaimAccepted(status_url=f"{base}/api/eval/claims/{claim_id}")


@router.get("/claims/{claim_id}")
async def claim_status(claim_id: UUID, runtime: RuntimeDep) -> EvalClaimStatus:
    async with runtime.pool.connection() as conn:
        claim = await get_claim(conn, claim_id)
    if claim is None:
        raise HTTPException(404, "unknown claim")
    # An officer who deletes a claim tidies the workbench: whoever sent it still gets its result.
    status = eval_status(claim.deleted_from or claim.status)
    result = None
    if status is EvalStatus.READY and claim.result is not None:
        result = EvalResult.model_validate(claim.result)
    return EvalClaimStatus(status=status, result=result)
