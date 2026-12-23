"""The hook reads `files` liberally: URLs, data: URIs, bare base64, or objects with either."""

import asyncio
import base64
from pathlib import Path

import pytest

from claims_api.eval_dto import EvalClaimRequest, FileObject
from claims_api.eval_files import request_key, to_new_files
from claims_api.files import FileRefError, safe_name
from claims_infra.db.claims_repo import NewFile
from claims_infra.storage import LocalStorage

PDF = b"%PDF-1.4\n%test\n"
B64 = base64.b64encode(PDF).decode()


def convert(tmp_path: Path, *refs: str | FileObject, max_bytes: int = 1000) -> list[NewFile]:
    return asyncio.run(to_new_files(list(refs), LocalStorage(tmp_path), max_bytes=max_bytes))


def test_urls_are_left_for_the_worker_to_download(tmp_path: Path) -> None:
    [file] = convert(tmp_path, "https://files.test/claims/CLM001/scan%2001.pdf")
    assert file.source_url == "https://files.test/claims/CLM001/scan%2001.pdf"
    assert file.name == "scan_01.pdf"
    assert file.storage_key is None


@pytest.mark.parametrize(
    "ref",
    [
        f"data:application/pdf;base64,{B64}",
        B64,
        FileObject(name="bill.pdf", content=B64),
        FileObject.model_validate({"filename": "bill", "content_base64": B64}),
    ],
)
def test_inline_content_is_decoded_checked_and_stored(
    tmp_path: Path, ref: str | FileObject
) -> None:
    [file] = convert(tmp_path, ref)
    assert file.media_type == "application/pdf"
    assert file.size_bytes == len(PDF)
    assert file.storage_key is not None
    assert file.name.endswith(".pdf")
    assert (tmp_path / file.storage_key).read_bytes() == PDF


@pytest.mark.parametrize(
    ("ref", "message"),
    [
        ("ftp://files.test/a.pdf", "http and https"),
        ("http://169.254.169.254:8080/latest", "standard web ports"),
        ("not base64 at all!", "neither a URL nor valid base64"),
        (base64.b64encode(b"<html></html>").decode(), "not a PDF"),
        ("data:application/pdf," + B64, "base64-encoded"),
        (FileObject(), "exactly one of url and content"),
        (FileObject(url="https://files.test/a.pdf", content=B64), "exactly one of url and content"),
        (base64.b64encode(PDF + b"x" * 2000).decode(), "larger than"),
    ],
)
def test_unusable_references_are_refused(
    tmp_path: Path, ref: str | FileObject, message: str
) -> None:
    with pytest.raises(FileRefError, match=message):
        convert(tmp_path, ref)


@pytest.mark.parametrize(
    ("name", "extension", "expected"),
    [
        ("IMG_5516.jpg", ".jpg", "IMG_5516.jpg"),
        ("../../etc/passwd", ".pdf", "etc_passwd.pdf"),
        ("bill#2.pdf", "", "bill_2.pdf"),
        (None, ".png", "file-3.png"),
        ("...", ".pdf", "file-3.pdf"),
    ],
)
def test_file_names_are_made_safe(name: str | None, extension: str, expected: str) -> None:
    assert safe_name(name, 3, extension) == expected


def test_the_request_key_identifies_the_request() -> None:
    body = EvalClaimRequest(claim_id="CLM001", policy_number="P1", files=["https://f.test/a"])
    files = [NewFile("a", source_url="https://f.test/a")]
    other = [NewFile("a", source_url="https://f.test/b")]
    assert request_key(body, files) == request_key(body, list(files))
    assert request_key(body, files) != request_key(body, other)
