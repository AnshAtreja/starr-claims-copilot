"""The claims pack, verified against data/manifest.sha256 before any run, and its labels: the
client's gold set for 20 claims, and our own fraud labels for all 60."""

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from claims_core.contract import EVAL_RESULT_FIELDS, FraudFlag

ROOT = Path(__file__).resolve().parents[3]
PACK = ROOT / "data" / "raw" / "starr_claims_v1"
MANIFEST = ROOT / "data" / "manifest.sha256"
FLAGS = ROOT / "evals" / "labels" / "fraud_flags.yaml"
IST = ZoneInfo("Asia/Kolkata")


def today() -> date:
    """The report date and the price table in force, in India time."""
    return datetime.now(IST).date()


@dataclass(frozen=True)
class Gold:
    """The client's labels for one claim."""

    fields: dict[str, str]  # the brief's five fields, as strings
    decision: str
    payable_amount: int
    reason: str
    policy_clauses: tuple[str, ...]


@dataclass(frozen=True)
class PackClaim:
    claim_id: str
    policy_number: str
    files: tuple[Path, ...]
    gold: Gold | None  # None for the 40 claims the client did not label
    flags: frozenset[FraudFlag]  # ours; empty means the claim is clean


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


def load_pack(pack: Path = PACK) -> list[PackClaim]:
    """Every claim in the pack, in claim order."""
    labels = json.loads((pack / "gold_set_20.json").read_text())
    gold = {entry["claim_id"]: _gold(entry) for entry in labels}
    flags = load_flags()
    return [
        PackClaim(
            claim_id=entry["claim_id"],
            policy_number=entry["policy_number"],
            files=tuple(pack / "claims" / entry["claim_id"] / name for name in entry["files"]),
            gold=gold.get(entry["claim_id"]),
            flags=flags.get(entry["claim_id"], frozenset()),
        )
        for entry in json.loads((pack / "claims_index.json").read_text())
    ]


def _gold(entry: dict[str, Any]) -> Gold:
    return Gold(
        fields={name: str(entry[name]) for name in EVAL_RESULT_FIELDS},
        decision=entry["decision"],
        payable_amount=int(entry["payable_amount"]),
        reason=str(entry["reason"]),
        policy_clauses=tuple(str(clause) for clause in entry["policy_clauses"]),
    )


def load_flags(path: Path = FLAGS) -> dict[str, frozenset[FraudFlag]]:
    """Claim id -> its flags. A code the brief does not have is an error, not a silent miss."""
    entries = yaml.safe_load(path.read_text())["flags"]
    return {
        claim_id: frozenset(FraudFlag(code) for code in entry["codes"])
        for claim_id, entry in entries.items()
    }
