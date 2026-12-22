"""The claims pack and its gold labels, verified against data/manifest.sha256 before any run."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
PACK = ROOT / "data" / "raw" / "starr_claims_v1"
MANIFEST = ROOT / "data" / "manifest.sha256"
IST = ZoneInfo("Asia/Kolkata")


def today() -> date:
    """The report date and the price table in force, in India time."""
    return datetime.now(IST).date()


@dataclass(frozen=True)
class GoldClaim:
    claim_id: str
    policy_number: str
    files: tuple[Path, ...]
    fields: dict[str, str]  # the brief's five fields, as strings
    decision: str
    payable_amount: int
    reason: str
    policy_clauses: tuple[str, ...]


def verify_pack(pack: Path = PACK, manifest: Path = MANIFEST) -> list[str]:
    """Manifest entries that are missing or changed (empty means the pack is exactly as pinned)."""
    problems: list[str] = []
    for line in manifest.read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        path = pack / name
        if not path.is_file():
            problems.append(f"missing: {name}")
        elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            problems.append(f"changed: {name}")
    return problems


def load_gold(pack: Path = PACK) -> list[GoldClaim]:
    index = {c["claim_id"]: c for c in json.loads((pack / "claims_index.json").read_text())}
    claims: list[GoldClaim] = []
    for gold in json.loads((pack / "gold_set_20.json").read_text()):
        entry = index[gold["claim_id"]]
        fields = {
            name: str(gold[name])
            for name in ("patient_name", "admission_date", "discharge_date", "diagnosis")
        }
        fields["total_billed"] = str(gold["total_billed"])
        claims.append(
            GoldClaim(
                claim_id=gold["claim_id"],
                policy_number=entry["policy_number"],
                files=tuple(pack / "claims" / gold["claim_id"] / f for f in entry["files"]),
                fields=fields,
                decision=gold["decision"],
                payable_amount=int(gold["payable_amount"]),
                reason=str(gold["reason"]),
                policy_clauses=tuple(str(c) for c in gold["policy_clauses"]),
            )
        )
    return claims
