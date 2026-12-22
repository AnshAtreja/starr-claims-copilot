"""Register the bills of the claims pack, so one that comes back in another claim is recognised.

    uv run python scripts/seed_bills.py        (or `make seed`)

Needs the claims pack (`make data`) and Postgres (`make up`). It runs the worker's own stages with
OCR only, so it costs nothing, and registers the bills in claim order: the claim with the lower
number is the original. Safe to run again: a bill keeps its first place.
"""

import asyncio
import json
import sys
from pathlib import Path

from claims_core.signals import flags
from claims_infra.db.bills_repo import PostgresBillRegister
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import open_pool
from claims_infra.documents.ocr import TesseractOcr
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings
from claims_worker.context import ClaimFile, ClaimRun, Deps
from claims_worker.pipeline import STAGES, run_pipeline

PACK = Path(__file__).resolve().parents[1] / "data" / "raw" / "starr_claims_v1"
CLAIMS_AT_ONCE = 4
FRAUD = [name for name, _ in STAGES].index("fraud")
READING, REGISTERING = STAGES[:FRAUD], STAGES[FRAUD : FRAUD + 1]


async def seed(settings: Settings) -> None:
    pool = await open_pool(settings.database_url, max_size=2)
    try:
        async with pool.connection() as conn:
            await migrate(conn)
        rulebook = load_rulebook(Path(settings.rulesets_dir))
        deps = Deps(TesseractOcr(settings.ocr_languages), None, rulebook,
                    PostgresBillRegister(pool), concurrency=2)  # fmt: skip
        slots = asyncio.Semaphore(CLAIMS_AT_ONCE)

        async def read(entry: dict[str, object]) -> ClaimRun:
            claim = load_claim(entry)
            async with slots:
                await run_pipeline(claim, deps, stages=READING)
            return claim

        index = json.loads((PACK / "claims_index.json").read_text())
        for claim in await asyncio.gather(*(read(entry) for entry in index)):
            await run_pipeline(claim, deps, stages=REGISTERING)
            found = ", ".join(flags(claim.signals))
            print(f"{claim.claim_id}: registered{f', {found}' if found else ''}")
    finally:
        await pool.close()


def load_claim(entry: dict[str, object]) -> ClaimRun:
    claim_id, names = str(entry["claim_id"]), entry["files"]
    assert isinstance(names, list)
    folder = PACK / "claims" / claim_id
    files = [ClaimFile(name, (folder / name).read_bytes()) for name in names]
    return ClaimRun(claim_id, files, str(entry["policy_number"]))


if __name__ == "__main__":
    if not PACK.is_dir():
        sys.exit(f"no claims pack at {PACK} (run `make data`)")
    asyncio.run(seed(Settings()))
