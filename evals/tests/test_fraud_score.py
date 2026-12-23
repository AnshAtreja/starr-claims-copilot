"""Fraud flags: how they are scored, which claims are run for them, and the labels file."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from claims_core.contract import FraudFlag
from claims_evals.dataset import Gold, PackClaim, load_flags
from claims_evals.report import write_report
from claims_evals.report_fraud import fraud_section
from claims_evals.results import ClaimOutcome, ConfigResult
from claims_evals.run import pick_claims
from claims_evals.score import FlagOutcome, flag_score

DUPLICATE, DATES = FraudFlag.DUPLICATE_BILL, FraudFlag.IMPOSSIBLE_DATES


def outcome(claim_id: str, raised: set[FraudFlag], expected: set[FraudFlag]) -> FlagOutcome:
    return FlagOutcome(claim_id, frozenset(raised), frozenset(expected))


FOUND = outcome("CLM-A", {DUPLICATE}, {DUPLICATE})
MISSED = outcome("CLM-B", set(), {DUPLICATE})
FALSE_ALARM = outcome("CLM-C", {DATES}, set())
CLEAN = outcome("CLM-D", set(), set())


def test_a_false_alarm_costs_precision_and_a_miss_costs_recall() -> None:
    score = flag_score([FOUND, MISSED, FALSE_ALARM, CLEAN])
    assert (score.precision, score.recall) == (1 / 2, 1 / 2)
    assert flag_score([FOUND, FALSE_ALARM]).recall == 1.0
    only = flag_score([FOUND, MISSED, FALSE_ALARM], (DUPLICATE,))
    assert (only.correct, only.raised, only.expected) == (1, 1, 2)


def test_a_run_that_raises_nothing_has_no_precision_to_boast_of() -> None:
    score = flag_score([MISSED, CLEAN])
    assert (score.precision, score.recall) == (None, 0.0)


def test_the_report_names_every_miss_and_false_alarm() -> None:
    claims = [
        ClaimOutcome(o.claim_id, [], None, o, [], {}, None)
        for o in (FOUND, MISSED, FALSE_ALARM, CLEAN)
    ]
    text = "\n".join(fraud_section([ConfigResult("ocr-only", claims)]))
    assert "- ocr-only: CLM-B duplicate_bill missed; CLM-C impossible_dates false" in text
    assert "| ocr-only | 4 | 0.50 (1/2) | 0.50 (1/2) | 1/2 | 0/0 +1 false | 0/0 | 0/0 |" in text


def test_claims_without_gold_labels_do_not_look_like_failures(tmp_path: Path) -> None:
    result = ConfigResult("ocr-only", [ClaimOutcome("CLM-D", [], None, CLEAN, [], {}, None)])
    path = write_report([result], tmp_path, date(2026, 12, 22), Decimal(88), core=None,
                        partial=True, command="make eval")  # fmt: skip
    fields = path.read_text().split("## Fields")[1].split("## Fraud flags")[0]
    assert "n/a" in fields
    assert "0.000" not in fields


def test_the_labels_use_the_briefs_codes(tmp_path: Path) -> None:
    labels = load_flags()
    assert labels
    assert all(claim_id.startswith("CLM") and codes for claim_id, codes in labels.items())
    typo = tmp_path / "flags.yaml"
    typo.write_text("flags: {CLM001: {codes: [duplicate_bills]}}")
    with pytest.raises(ValueError, match="duplicate_bills"):
        load_flags(typo)


def test_the_claims_to_run() -> None:
    gold = PackClaim("CLM-A", "P", (), Gold({}, "approve", 1, "", ()), frozenset())
    unlabelled = PackClaim("CLM-B", "P", (), None, frozenset())
    pack = [gold, unlabelled]
    assert pick_claims(pack, "pack") == pack
    assert pick_claims(pack, "gold") == [gold]
    assert pick_claims(pack, "CLM-B") == [unlabelled]
