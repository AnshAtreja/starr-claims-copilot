"""Turns the request's `files` into claim files. URLs are checked for shape now and downloaded by
the worker, which checks every address it connects to; inline content is decoded, checked and
stored now, so the worker never sees a malformed file reference."""

import base64
import binascii
import hashlib
import json
import re
from collections.abc import Sequence
from urllib.parse import unquote, urlsplit

from claims_api.eval_dto import EvalClaimRequest, FileObject
from claims_infra.db.claims_repo import NewFile
from claims_infra.documents.render import sniff_media_type
from claims_infra.download import DownloadError, check_url
from claims_infra.storage import LocalStorage

_EXTENSIONS = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png"}
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_SPACE = re.compile(r"\s+")


class FileRefError(ValueError):
    """A file reference the hook cannot use (the client gets a 422 with this message)."""


async def to_new_files(
    refs: Sequence[str | FileObject], storage: LocalStorage, *, max_bytes: int
) -> list[NewFile]:
    return [
        await _to_new_file(ref, position, storage, max_bytes)
        for position, ref in enumerate(refs, start=1)
    ]


def request_key(body: EvalClaimRequest, files: Sequence[NewFile]) -> str:
    """The same request sent twice is one claim: a retried POST never processes a claim twice."""
    canonical = {
        "claim_id": body.claim_id,
        "policy_number": body.policy_number,
        "network": body.network,
        "files": [f.source_url or f"sha256:{f.sha256}" for f in files],
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()
    return "eval_hook:" + hashlib.sha256(encoded).hexdigest()


async def _to_new_file(
    ref: str | FileObject, position: int, storage: LocalStorage, max_bytes: int
) -> NewFile:
    url, name, content = _unpack(ref, position)
    if content is not None:
        data = _decode(content, position, max_bytes)
        media_type = sniff_media_type(data)
        if media_type is None:
            raise FileRefError(f"file {position} is not a PDF, JPEG or PNG")
        key = await storage.put(data, prefix="files")
        return NewFile(
            safe_name(name, position, _EXTENSIONS[media_type]),
            sha256=hashlib.sha256(data).hexdigest(),
            media_type=media_type,
            size_bytes=len(data),
            storage_key=key,
        )
    assert url is not None
    try:
        check_url(url)
    except DownloadError as exc:
        raise FileRefError(f"file {position}: {exc}") from exc
    return NewFile(safe_name(name or _url_name(url), position, ""), source_url=url)


def _unpack(ref: str | FileObject, position: int) -> tuple[str | None, str | None, str | None]:
    """(url, name, base64 content), exactly one of url and content set."""
    if isinstance(ref, FileObject):
        if (ref.url is None) == (ref.content is None):
            raise FileRefError(f"file {position} needs exactly one of url and content")
        if ref.content is not None:
            return None, ref.name, _strip_data_uri(ref.content, position)
        return ref.url, ref.name, None
    text = ref.strip()
    if text.startswith("data:"):
        return None, None, _strip_data_uri(text, position)
    if "://" in text:
        return text, None, None
    return None, None, text


def _strip_data_uri(text: str, position: int) -> str:
    if not text.startswith("data:"):
        return text
    header, _, payload = text.partition(",")
    if not header.endswith(";base64"):
        raise FileRefError(f"file {position}: a data: URI must be base64-encoded")
    return payload


def _decode(content: str, position: int, max_bytes: int) -> bytes:
    compact = _SPACE.sub("", content).replace("-", "+").replace("_", "/")
    if len(compact) * 3 // 4 > max_bytes:
        raise FileRefError(f"file {position} is larger than {max_bytes} bytes")
    try:
        return base64.b64decode(compact + "=" * (-len(compact) % 4), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise FileRefError(f"file {position} is neither a URL nor valid base64") from exc


def safe_name(name: str | None, position: int, extension: str) -> str:
    """A file name safe to show and to use in page ids ("<name>#<page>")."""
    cleaned = _UNSAFE.sub("_", name or "").strip("._")[:100]
    if not cleaned:
        return f"file-{position}{extension}"
    if extension and "." not in cleaned:
        return cleaned + extension
    return cleaned


def _url_name(url: str) -> str:
    return unquote(urlsplit(url).path.rsplit("/", 1)[-1])
