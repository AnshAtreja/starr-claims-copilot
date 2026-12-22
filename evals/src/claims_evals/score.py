"""Scoring against the gold set. Pure: the same predictions always give the same score.

Fields: a true positive when the prediction matches the gold value, a false positive when a value
was predicted but is wrong, and a false negative when the gold value was not recovered (missing or
wrong). A wrong value therefore costs both precision and recall.

Decisions: the decision, the payable in whole rupees, the set of clauses applied and the reason
text are each right or wrong per claim. A claim that did not finish is wrong on all four, and its
payable error is the whole gold amount.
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


@dataclass(frozen=True)
class DecisionOutcome:
    claim_id: str
    decision: str | None  # None: the claim did not finish
    payable: Decimal | None
    clauses: tuple[str, ...]
    reason: str
    expected_decision: str
    expected_payable: Decimal
    expected_clauses: tuple[str, ...]
    expected_reason: str

    @property
    def decision_correct(self) -> bool:
        return self.decision == self.expected_decision

    @property
    def payable_exact(self) -> bool:
        return self.payable is not None and self.payable == self.expected_payable

    @property
    def payable_error(self) -> Decimal:
        return abs((self.payable or Decimal(0)) - self.expected_payable)

    @property
    def clauses_correct(self) -> bool:
        return self.decision is not None and set(self.clauses) == set(self.expected_clauses)

    @property
    def reason_correct(self) -> bool:
        return self.decision is not None and self.reason == self.expected_reason


@dataclass(frozen=True)
class DecisionScore:
    decisions: int  # right, out of total
    payable_exact: int
    clauses: int
    reasons: int
    total: int
    mean_abs_error: Decimal  # rupees per claim
    max_abs_error: Decimal


def decision_score(outcomes: Sequence[DecisionOutcome]) -> DecisionScore:
    errors = [o.payable_error for o in outcomes] or [Decimal(0)]
    return DecisionScore(
        decisions=sum(o.decision_correct for o in outcomes),
        payable_exact=sum(o.payable_exact for o in outcomes),
        clauses=sum(o.clauses_correct for o in outcomes),
        reasons=sum(o.reason_correct for o in outcomes),
        total=len(outcomes),
        mean_abs_error=(sum(errors, Decimal(0)) / len(errors)).quantize(Decimal("0.01")),
        max_abs_error=max(errors),
    )
