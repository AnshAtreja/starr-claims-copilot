"""The committed rulesets load, and their clause index is the wording PDF's own text."""

import hashlib
import shutil
from pathlib import Path

import pytest

from claims_infra.documents.wording import clause_index, split_clauses
from claims_infra.errors import RulesetError
from claims_infra.rulesets import load_rulebook

ROOT = Path(__file__).resolve().parents[3]
RULESETS = ROOT / "rulesets"
POLICIES = ROOT / "data" / "raw" / "starr_claims_v1" / "policies"


def test_the_committed_rulesets_load() -> None:
    book = load_rulebook(RULESETS)
    assert sorted(r.plan for r in book.rulesets) == ["family", "senior", "smart"]
    assert book.terms.version.startswith("wording-")


@pytest.mark.skipif(not POLICIES.is_dir(), reason="claims pack not fetched (make data)")
@pytest.mark.parametrize("plan", ["smart", "family", "senior"])
def test_each_clause_index_is_the_wording_pdf_verbatim(plan: str) -> None:
    ruleset = load_rulebook(RULESETS).ruleset(plan, None)
    assert ruleset is not None
    pdf = POLICIES / ruleset.wording.file
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == ruleset.wording.sha256
    assert clause_index(pdf) == dict(ruleset.clauses)


def test_clause_references_inside_a_clause_do_not_split_it() -> None:
    body = "1.1 Cover. 2.1 Room rent up to a limit. 2.2 Above the limit in 2.1, scale. 2.3 Caps."
    assert split_clauses(body) == {
        "1.1": "Cover.",
        "2.1": "Room rent up to a limit.",
        "2.2": "Above the limit in 2.1, scale.",  # "2.1" here is a reference, not a clause
        "2.3": "Caps.",
    }


def test_a_broken_ruleset_stops_the_load_with_its_file_name(tmp_path: Path) -> None:
    for f in RULESETS.glob("*.yaml"):
        shutil.copy(f, tmp_path / f.name)
    broken = tmp_path / "smart-2026.1.yaml"
    broken.write_text(broken.read_text().replace("percent: 10", "percent: 10.5"))
    with pytest.raises(RulesetError, match=r"smart-2026\.1\.yaml"):
        load_rulebook(tmp_path)


def test_two_versions_cannot_share_a_name(tmp_path: Path) -> None:
    for f in RULESETS.glob("*.yaml"):
        shutil.copy(f, tmp_path / f.name)
    shutil.copy(RULESETS / "smart-2026.1.yaml", tmp_path / "smart-copy.yaml")
    with pytest.raises(RulesetError, match="repeat"):
        load_rulebook(tmp_path)


def test_the_wording_table_is_required(tmp_path: Path) -> None:
    shutil.copy(RULESETS / "smart-2026.1.yaml", tmp_path / "smart-2026.1.yaml")
    with pytest.raises(RulesetError, match="wording"):
        load_rulebook(tmp_path)
