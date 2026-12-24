"""Put claims of the pack in the queue as if they had just arrived, to try the workbench.

    uv run python scripts/load_claims.py CLM001 CLM016        (all 60 when none is named)

A worker then reads them. What a model answered in earlier evals (data/work/llm-cache) is copied
into the worker's cache first, so reading the same pages again costs nothing. To be sure that no
model is called, run the worker with LLM_CACHE_MODE=read_only. Safe to run again: a claim that is
already there stays as it is. Needs `make data`, `make up` and, for duplicate bills, `make seed`.
"""

import argparse
import asyncio
import hashlib
import json
import sys
from pathlib import Path

from claims_infra.db.claims_repo import NewClaim, NewFile, create_claim
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import Pool, open_pool
from claims_infra.db.reply_cache import PostgresReplyCache
from claims_infra.documents.render import sniff_media_type
from claims_infra.llm.cache import FileReplyCache
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage

DATA = Path(__file__).resolve().parents[1] / "data"
PACK = DATA / "raw" / "starr_claims_v1"
RECORDED = DATA / "work" / "llm-cache"


async def load(settings: Settings, entries: list[dict[str, object]]) -> None:
    pool = await open_pool(settings.database_url, max_size=2)
    try:
        async with pool.connection() as conn:
            await migrate(conn)
        print(f"{await copy_replies(pool)} recorded model replies are at hand")
        storage = LocalStorage(Path(settings.storage_local_root))
        for entry in entries:
            claim = await new_claim(entry, storage)
            async with pool.connection() as conn:
                _, created = await create_claim(conn, claim)
            print(f"{claim.external_id}: {'queued' if created else 'already there'}")
    finally:
        await pool.close()


async def copy_replies(pool: Pool) -> int:
    recorded, cache = FileReplyCache(RECORDED), PostgresReplyCache(pool)
    keys = [path.stem for path in RECORDED.glob("*/*.json")]
    for key in keys:
        if reply := await recorded.get(key):
            await cache.put(key, reply)
    return len(keys)


async def new_claim(entry: dict[str, object], storage: LocalStorage) -> NewClaim:
    claim_id, names = str(entry["claim_id"]), entry["files"]
    assert isinstance(names, list)
    files = []
    for name in names:
        data = (PACK / "claims" / claim_id / name).read_bytes()
        files.append(NewFile(
            name, sha256=hashlib.sha256(data).hexdigest(), media_type=sniff_media_type(data),
            size_bytes=len(data), storage_key=await storage.put(data, prefix="files"),
        ))  # fmt: skip
    policy = str(entry["policy_number"])
    network = None  # the pack does not say whether its hospitals are in the network
    return NewClaim(claim_id, policy, "seed", network, f"pack:{claim_id}", files)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("claims", nargs="*", metavar="CLAIM")
    wanted = parser.parse_args().claims
    index = {entry["claim_id"]: entry for entry in json.loads(
        (PACK / "claims_index.json").read_text()
    )}  # fmt: skip
    if unknown := set(wanted) - set(index):
        print(f"not in the claims pack: {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    asyncio.run(load(Settings(), [index[claim] for claim in wanted or index]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
