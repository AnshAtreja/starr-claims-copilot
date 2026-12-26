"""Files that arrive with a request: checked, named safely and put in storage."""

import hashlib
import re

import structlog
from fastapi import HTTPException

from claims_infra.db.claims_repo import NewFile
from claims_infra.documents.render import sniff_media_type
from claims_infra.storage import LocalStorage

log = structlog.get_logger()

_EXTENSIONS = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png"}
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


class FileRefError(ValueError):
    """A file the claim cannot use (the client gets a 422 with this message)."""


def check_room(storage: LocalStorage) -> None:
    """Called before a claim is taken in."""
    if not storage.has_room():
        log.error("claim_refused", reason="disk nearly full")
        raise HTTPException(503, "The server takes no new claims now: its disk is nearly full")


async def store_new_file(
    data: bytes, name: str | None, position: int, storage: LocalStorage
) -> NewFile:
    media_type = sniff_media_type(data)
    if media_type is None:
        raise FileRefError(f"{name or f'file {position}'} is not a PDF, JPEG or PNG")
    key = await storage.put(data, prefix="files")
    return NewFile(
        safe_name(name, position, _EXTENSIONS[media_type]),
        sha256=hashlib.sha256(data).hexdigest(),
        media_type=media_type,
        size_bytes=len(data),
        storage_key=key,
    )


def safe_name(name: str | None, position: int, extension: str) -> str:
    """A file name safe to show and to use in page ids ("<name>#<page>")."""
    cleaned = _UNSAFE.sub("_", name or "").strip("._")[:100]
    if not cleaned:
        return f"file-{position}{extension}"
    if extension and "." not in cleaned:
        return cleaned + extension
    return cleaned
