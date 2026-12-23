"""Load what the claims pack tells us into the local stack.

    uv run python scripts/seed_pack.py        (`make seed`)

- The bills go into the register, so one that comes back in another claim is recognised. They are
  registered in claim order: the claim with the lower number is the original. Safe to run again: a
  bill keeps its first place.
- The members go into the policy file of the mock core (`make core-mock`), so the pack's claims can
  be looked up locally. The file holds names, so it stays in data/work/, which is never committed.

Needs the claims pack (`make data`) and Postgres (`make up`). It runs the worker's own stages with
OCR only, so it costs nothing.
"""

import asyncio
import json
import sys
from pathlib import Path

from claims_core.inputs import member_documents
from claims_core.policy import RuleBook
from claims_core.signals import flags
from claims_infra.db.bills_repo import PostgresBillRegister
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import open_pool
from claims_infra.documents.ocr import TesseractOcr
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings
from claims_worker.context import ClaimFile, ClaimRun, Deps
from claims_worker.pipeline import STAGES, run_pipeline

DATA = Path(__file__).resolve().parents[1] / "data"
PACK = DATA / "raw" / "starr_claims_v1"
MOCK_POLICIES = DATA / "work" / "core-policies.json"
# Only the core knows when a policy first started, and no document shows it. This date is made up,
# early enough that no waiting period applies.
FIRST_START = "2020-04-01"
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
        claims = await asyncio.gather(*(read(entry) for entry in index))
        for claim in claims:
            await run_pipeline(claim, deps, stages=REGISTERING)
            found = ", ".join(flags(claim.signals))
            print(f"{claim.claim_id}: registered{f', {found}' if found else ''}")
    finally:
        await pool.close()
    policies = {claim.policy_number: core_policy(claim, rulebook) for claim in claims}
    MOCK_POLICIES.parent.mkdir(parents=True, exist_ok=True)
    MOCK_POLICIES.write_text(json.dumps(list(policies.values()), indent=1), encoding="utf-8")
    print(f"{len(policies)} policies for the mock core: {MOCK_POLICIES.relative_to(DATA.parent)}")


def load_claim(entry: dict[str, object]) -> ClaimRun:
    claim_id, names = str(entry["claim_id"]), entry["files"]
    assert isinstance(names, list)
    folder = PACK / "claims" / claim_id
    files = [ClaimFile(name, (folder / name).read_bytes()) for name in names]
    return ClaimRun(claim_id, files, str(entry["policy_number"]))


def core_policy(claim: ClaimRun, rulebook: RuleBook) -> dict[str, str]:
    """The claim's ID card as the core would record it, under the contract's element names."""
    assert claim.facts is not None
    card = {name: value or "" for name, value in member_documents(claim.facts).items()}
    plan = rulebook.plan_for(card["plan"]) or ""
    return {
        "PolicyNumber": claim.policy_number or "", "Plan": plan.upper(),
        "MemberName": card["patient_name"], "Age": card["age"], "Gender": "",
        "DateOfBirth": card["date_of_birth"], "SumInsured": card["sum_insured"],
        "FirstPolicyStartDate": FIRST_START,
    }  # fmt: skip


if __name__ == "__main__":
    if not PACK.is_dir():
        sys.exit(f"no claims pack at {PACK} (run `make data`)")
    asyncio.run(seed(Settings()))
