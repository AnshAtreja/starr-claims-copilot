import asyncio
import hashlib
from pathlib import Path

import pytest

from claims_infra.storage import LocalStorage, StorageError


def test_keys_come_from_the_bytes_so_storing_twice_is_one_copy(tmp_path: Path) -> None:
    storage = LocalStorage(tmp_path)
    data = b"%PDF-1.4 example"
    first = asyncio.run(storage.put(data, prefix="files", suffix=".pdf"))
    second = asyncio.run(storage.put(data, prefix="files", suffix=".pdf"))
    digest = hashlib.sha256(data).hexdigest()
    assert first == second == f"files/{digest[:2]}/{digest}.pdf"
    assert asyncio.run(storage.get(first)) == data
    assert len(list(tmp_path.rglob("*.pdf"))) == 1


@pytest.mark.parametrize("key", ["../etc/passwd", "files/ab/../../x", "/abs/path", "files/zz"])
def test_keys_that_are_not_ours_are_refused(tmp_path: Path, key: str) -> None:
    with pytest.raises(StorageError):
        asyncio.run(LocalStorage(tmp_path).get(key))
