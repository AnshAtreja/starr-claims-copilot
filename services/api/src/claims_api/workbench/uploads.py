"""A claim uploaded by an officer: its files are stored, and a worker reads them."""

import hashlib
from typing import Annotated
from uuid import UUID

import structlog
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, StringConstraints

from claims_api.files import FileRefError, check_room, store_new_file
from claims_api.runtime import Runtime, RuntimeDep
from claims_api.workbench.auth import CurrentUser
from claims_infra.db.claims_repo import NewClaim, NewFile, create_claim

log = structlog.get_logger()

# As typed, without the spaces around it; spaces alone are no id.
Id = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64), Form()]


class Uploaded(BaseModel):
    id: UUID
    created: bool  # false: the same claim with the same files was already here


router = APIRouter(prefix="/api/claims", tags=["claims"])


@router.post("", status_code=201)
async def upload(
    runtime: RuntimeDep,
    user: CurrentUser,
    claim_id: Id,
    policy_number: Id,
    files: Annotated[list[UploadFile], File(min_length=1)],
    network: Annotated[bool | None, Form()] = None,
) -> Uploaded:
    check_room(runtime.storage)
    try:
        stored = await _store(files, runtime)
    except FileRefError as exc:  # in the shape of FastAPI's own validation errors
        problem = {"type": "bad_file", "loc": ["body", "files"], "msg": str(exc)}
        raise HTTPException(422, [problem]) from exc
    same = "\n".join((claim_id, policy_number, str(network), *(str(f.sha256) for f in stored)))
    claim = NewClaim(claim_id, policy_number, "upload", network,
                     "upload:" + hashlib.sha256(same.encode()).hexdigest(), stored)  # fmt: skip
    async with runtime.pool.connection() as conn:
        new_id, created = await create_claim(conn, claim, actor=user.actor)
    log.info("claim_uploaded", claim_id=str(new_id), created=created, files=len(stored))
    return Uploaded(id=new_id, created=created)


async def _store(files: list[UploadFile], runtime: Runtime) -> list[NewFile]:
    settings = runtime.settings
    if len(files) > settings.claim_max_files:
        raise FileRefError(f"at most {settings.claim_max_files} files per claim")
    limit, stored = settings.claim_max_file_mb * 1024 * 1024, []
    for position, file in enumerate(files, start=1):
        data = await file.read(limit + 1)
        if len(data) > limit:
            name = file.filename or f"file {position}"
            raise FileRefError(f"{name} is larger than {settings.claim_max_file_mb} MB")
        stored.append(await store_new_file(data, file.filename, position, runtime.storage))
    return stored
