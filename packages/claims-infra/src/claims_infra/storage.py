"""Content-addressed storage for claim files and page images.

A key is derived from the bytes (SHA-256), so storing the same file twice is free and a retried
download can never create a second copy. Local disk today; the same interface fits S3 in Mumbai.
"""

import asyncio
import hashlib
import re
import shutil
from pathlib import Path

from claims_infra.errors import InfraError

_KEY = re.compile(r"^[a-z]+/[0-9a-f]{2}/[0-9a-f]{64}(\.[a-z0-9]{1,5})?$")


class StorageError(InfraError):
    pass


class LocalStorage:
    def __init__(self, root: Path, *, keep_free_mb: int = 0) -> None:
        self._root, self._keep_free = root, keep_free_mb * 1024 * 1024

    def has_room(self) -> bool:
        """Ask before starting on another claim. The database is on the same disk as a rule, and it
        stops when that is full: so there are no new claims, but officers can go on deciding."""
        self._root.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self._root).free >= self._keep_free

    async def put(self, data: bytes, *, prefix: str, suffix: str = "") -> str:
        digest = hashlib.sha256(data).hexdigest()
        key = f"{prefix}/{digest[:2]}/{digest}{suffix}"
        await asyncio.to_thread(self._write, key, data)
        return key

    async def get(self, key: str) -> bytes:
        return await asyncio.to_thread(self._path(key).read_bytes)

    def _path(self, key: str) -> Path:
        if not _KEY.match(key):  # keys come from our own database, but never trust a path
            raise StorageError(f"invalid storage key {key!r}")
        return self._root / key

    def _write(self, key: str, data: bytes) -> None:
        path = self._path(key)
        if path.exists():
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_bytes(data)
        temporary.replace(path)
