"""Field-level scoring against the gold set. Pure: the same predictions always give the same score.

A field is a true positive when the prediction matches the gold value, a false positive when a
value was predicted but is wrong, and a false negative when the gold value was not recovered
(missing or wrong). A wrong value therefore costs both precision and recall.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from claims_core.contract import EVAL_RESULT_FIELDS
from claims_core.normalise import name_key


@dataclass(frozen=True)
class FieldOutcome:
    claim_id: str
    field: str
    status: str  # "correct", "wrong" or "missing"
    predicted: str | None
    expected: str


def matches(field: str, predicted: str, expected: str) -> bool:
    if field == "patient_name":
        return name_key(predicted) == name_key(expected)
    if field == "diagnosis":
        return " ".join(predicted.casefold().split()) == " ".join(expected.casefold().split())
    if field == "total_billed":
        try:
            return Decimal(predicted) == Decimal(expected)
        except InvalidOperation:
            return False
    return predicted == expected


def score_claim(
    claim_id: str, predicted: Mapping[str, str | None], expected: Mapping[str, str]
) -> list[FieldOutcome]:
    outcomes: list[FieldOutcome] = []
    for field in EVAL_RESULT_FIELDS:
        value, gold = predicted.get(field), expected[field]
        if value is None:
            status = "missing"
        else:
            status = "correct" if matches(field, value, gold) else "wrong"
        outcomes.append(FieldOutcome(claim_id, field, status, value, gold))
    return outcomes


@dataclass(frozen=True)
class FieldScore:
    precision: float
    recall: float
    f1: float
    correct: int
    total: int


def f1(outcomes: Sequence[FieldOutcome]) -> FieldScore:
    correct = sum(o.status == "correct" for o in outcomes)
    predicted = sum(o.status != "missing" for o in outcomes)
    total = len(outcomes)
    precision = correct / predicted if predicted else 0.0
    recall = correct / total if total else 0.0
    harmonic = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return FieldScore(precision, recall, harmonic, correct, total)
