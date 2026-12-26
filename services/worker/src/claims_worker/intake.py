"""Stage 1: get every claim file into storage (download for the eval hook) and load its bytes.

Downloads are checkpointed by storing the file and its key: a retried claim never downloads a
file twice, and identical files share one stored copy (content addressing).
"""

import hashlib
from typing import Any
from uuid import UUID

import httpx2
from psycopg_pool import AsyncConnectionPool

from claims_infra.db.claims_repo import get_files, store_file
from claims_infra.documents.render import sniff_media_type
from claims_infra.download import download
from claims_infra.errors import about_file
from claims_infra.storage import LocalStorage
from claims_worker.context import ClaimFile


async def fetch_files(
    pool: AsyncConnectionPool[Any],
    storage: LocalStorage,
    client: httpx2.AsyncClient,
    claim_id: UUID,
    *,
    max_bytes: int,
) -> list[ClaimFile]:
    async with pool.connection() as conn:
        rows = await get_files(conn, claim_id)
    files: list[ClaimFile] = []
    for row in rows:
        if row.storage_key is None:
            assert row.source_url is not None, "an uploaded file is stored when received"
            with about_file(row.name):
                data = await download(row.source_url, client, max_bytes=max_bytes)
            key = await storage.put(data, prefix="files")
            async with pool.connection() as conn:
                await store_file(
                    conn, row.id, sha256=hashlib.sha256(data).hexdigest(),
                    media_type=sniff_media_type(data) or "", size=len(data), storage_key=key,
                )  # fmt: skip
        else:
            data = await storage.get(row.storage_key)
        files.append(ClaimFile(row.name, data))  # names are unique within a claim
    return files
