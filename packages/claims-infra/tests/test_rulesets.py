"""The committed rulesets load, and their clause index is the wording PDF's own text, or the
client's own words where a change request added a clause."""

import hashlib
import re
import shutil
from pathlib import Path

import pytest

from claims_infra.documents.wording import clause_index, split_clauses
from claims_infra.errors import RulesetError
from claims_infra.rulesets import load_rulebook

ROOT = Path(__file__).resolve().parents[3]
RULESETS = ROOT / "rulesets"
POLICIES = ROOT / "data" / "raw" / "starr_claims_v1" / "policies"
CHANGE_REQUESTS = ROOT / "docs" / "change-requests"
VERSIONS = [f"{plan}-{year}.1" for plan in ("family", "senior", "smart") for year in (2026, 2027)]


def test_the_committed_rulesets_load() -> None:
    book = load_rulebook(RULESETS)
    assert sorted(r.version for r in book.rulesets) == VERSIONS
    assert book.terms.version.startswith("wording-")


@pytest.mark.skipif(not POLICIES.is_dir(), reason="claims pack not fetched (make data)")
@pytest.mark.parametrize("version", VERSIONS)
def test_each_clause_index_is_the_wording_pdf_verbatim(version: str) -> None:
    ruleset = load_rulebook(RULESETS).version(version)
    assert ruleset is not None
    pdf = POLICIES / ruleset.wording.file
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == ruleset.wording.sha256
    printed = {id_: text for id_, text in ruleset.clauses.items() if not id_.startswith("CR-")}
    assert clause_index(pdf) == printed


@pytest.mark.parametrize("version", VERSIONS)
def test_a_clause_of_a_change_request_is_in_the_clients_words(version: str) -> None:
    ruleset = load_rulebook(RULESETS).version(version)
    assert ruleset is not None
    added = {id_: text for id_, text in ruleset.clauses.items() if id_.startswith("CR-")}
    assert set(added) == (set() if "2026" in version else {"CR-001.1", "CR-001.2"})
    for clause_id, text in added.items():
        document = (CHANGE_REQUESTS / f"{clause_id.partition('.')[0]}.md").read_text()
        quoted = " ".join(re.sub(r"^> ?(- )?", "", line).strip()
                          for line in document.splitlines() if line.startswith(">"))  # fmt: skip
        for sentence in re.split(r"(?<=\.) ", text):
            assert sentence in quoted, (clause_id, sentence)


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


@pytest.mark.parametrize("shared", ["wording", "hindi"])
def test_the_wording_table_and_the_words_in_hindi_are_required(tmp_path: Path, shared: str) -> None:
    for f in RULESETS.glob("*.yaml"):
        if not f.name.startswith(shared):
            shutil.copy(f, tmp_path / f.name)
    with pytest.raises(RulesetError, match=f"expected one {shared}-"):
        load_rulebook(tmp_path)


@pytest.mark.parametrize(
    ("name", "pattern"), [("wording-2026.1.yaml", "admission kit"), ("hindi-2026.1.yaml", "विजिट")]
)
def test_a_broken_pattern_stops_the_load_with_its_file_name(
    tmp_path: Path, name: str, pattern: str
) -> None:
    for f in RULESETS.glob("*.yaml"):
        shutil.copy(f, tmp_path / f.name)
    text = (tmp_path / name).read_text(encoding="utf-8")
    (tmp_path / name).write_text(text.replace(f"['{pattern}']", f"['({pattern}']"), "utf-8")
    with pytest.raises(RulesetError, match=name):
        load_rulebook(tmp_path)
