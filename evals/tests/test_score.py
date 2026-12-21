import pytest

from claims_evals.configs import route_updates
from claims_evals.score import f1, matches, score_claim

GOLD = {
    "patient_name": "Naveen Iyer",
    "admission_date": "2026-10-14",
    "discharge_date": "2026-10-20",
    "diagnosis": "Pneumonia",
    "total_billed": "84900",
}


def test_values_are_compared_by_meaning_not_formatting() -> None:
    assert matches("patient_name", "NAVEEN  IYER.", "Naveen Iyer")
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
