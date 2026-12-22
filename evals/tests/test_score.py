from decimal import Decimal

import pytest

from claims_evals.configs import route_updates
from claims_evals.score import DecisionOutcome, decision_score, f1, matches, score_claim

GOLD = {
    "patient_name": "Ravi Inamdar",
    "admission_date": "2026-10-14",
    "discharge_date": "2026-10-20",
    "diagnosis": "Pneumonia",
    "total_billed": "84900",
}


def test_values_are_compared_by_meaning_not_formatting() -> None:
    assert matches("patient_name", "RAVI  INAMDAR.", "Ravi Inamdar")
    assert matches("total_billed", "84900.00", "84900")
    assert matches("diagnosis", "pneumonia", "Pneumonia")
    assert not matches("discharge_date", "2026-10-21", "2026-10-20")


def test_a_wrong_value_costs_precision_and_recall_a_missing_one_only_recall() -> None:
    predicted: dict[str, str | None] = dict(GOLD) | {"total_billed": "97250.00", "diagnosis": None}
    score = f1(score_claim("CLM007", predicted, GOLD))
    assert (score.correct, score.total) == (3, 5)
    assert score.precision == pytest.approx(3 / 4)
    assert score.recall == pytest.approx(3 / 5)


def test_route_overrides_name_real_tasks() -> None:
    assert route_updates("extract=gemini:a+reread=gemini:b") == {
        "llm_route_extract_page": "gemini:a",
        "llm_route_reread_page": "gemini:b",
    }
    with pytest.raises(ValueError, match="bad configuration"):
        route_updates("extrct=gemini:a")


def decided(decision: str | None, payable: str | None, clauses: tuple[str, ...] = ("5.1",),
            reason: str = "Payable as per policy") -> DecisionOutcome:  # fmt: skip
    return DecisionOutcome(
        "CLM010", decision, Decimal(payable) if payable else None, clauses, reason,
        "partial", Decimal(44145), ("4.1", "4.2", "5.1"), "Payable as per policy",
    )  # fmt: skip


def test_a_payable_one_rupee_off_is_not_exact_but_costs_only_one_rupee() -> None:
    right = decided("partial", "44145", ("5.1", "4.2", "4.1"))
    off = decided("partial", "44144", ("4.1", "4.2", "5.1"))
    assert (right.payable_exact, right.clauses_correct, right.reason_correct) == (True,) * 3
    score = decision_score([right, off])
    assert (score.decisions, score.payable_exact, score.clauses) == (2, 1, 2)
    assert (score.mean_abs_error, score.max_abs_error) == (Decimal("0.50"), Decimal(1))


def test_an_unfinished_claim_is_wrong_on_everything_and_costs_its_whole_amount() -> None:
    lost = decided(None, None, (), "")
    assert (lost.decision_correct, lost.payable_exact, lost.clauses_correct) == (False,) * 3
    assert decision_score([lost]).mean_abs_error == Decimal("44145.00")
