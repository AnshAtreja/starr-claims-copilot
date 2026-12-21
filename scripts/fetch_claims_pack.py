"""Put the Starr claims pack into data/raw/ and verify it against data/manifest.sha256.

Usage:
    uv run python scripts/fetch_claims_pack.py                    # download from the brief's URL
    uv run python scripts/fetch_claims_pack.py --from <pack-dir>  # copy an existing local copy

Claim documents are never committed. Verification ties every eval number to exactly these files.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

PACK_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832538736-starr_claims_v1.zip"
ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "data" / "raw" / "starr_claims_v1"
MANIFEST = ROOT / "data" / "manifest.sha256"
MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify(pack_dir: Path) -> list[str]:
    """Return manifest entries that are missing or changed under pack_dir (empty = verified)."""
    problems: list[str] = []
    for line in MANIFEST.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, rel = line.split(maxsplit=1)
        path = pack_dir / rel
        if not path.is_file():
            problems.append(f"missing: {rel}")
        elif sha256_file(path) != expected:
            problems.append(f"changed: {rel}")
    return problems


def _pack_root(extracted: Path) -> Path:
    """The directory that holds claims_index.json, wherever the archive put it."""
    for index in extracted.rglob("claims_index.json"):
        return index.parent
    raise RuntimeError("claims_index.json not found in the archive")


def _safe_extract(archive: zipfile.ZipFile, dest: Path) -> None:
    """Extract, refusing entries that would land outside dest (zip-slip)."""
    dest = dest.resolve()
    for member in archive.infolist():
        if not (dest / member.filename).resolve().is_relative_to(dest):
            raise RuntimeError(f"unsafe path in archive: {member.filename}")
    archive.extractall(dest)


def _download(url: str, out: Path) -> None:
    with urllib.request.urlopen(url, timeout=120) as response, out.open("wb") as fh:
        received = 0
        while chunk := response.read(1 << 20):
            received += len(chunk)
            if received > MAX_DOWNLOAD_BYTES:
                raise RuntimeError("download exceeds the size limit")
            fh.write(chunk)


def _install(source_root: Path) -> None:
    if TARGET.exists():
        shutil.rmtree(TARGET)
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source_root, TARGET)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="source", type=Path, help="existing local pack directory")
    args = parser.parse_args()

    if TARGET.exists() and not verify(TARGET):
        print(f"claims pack already in place and verified: {TARGET.relative_to(ROOT)}")
        return 0

    if args.source:
        _install(args.source.expanduser().resolve())
    else:
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / "pack.zip"
            print(f"downloading {PACK_URL}")
            _download(PACK_URL, zip_path)
            with zipfile.ZipFile(zip_path) as archive:
                _safe_extract(archive, Path(tmp) / "x")
            _install(_pack_root(Path(tmp) / "x"))

    problems = verify(TARGET)
    if problems:
        print("manifest check FAILED:", *problems[:20], sep="\n  ")
        return 1
    print(f"claims pack verified ({sum(1 for _ in TARGET.rglob('*') if _.is_file())} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
