"""make eval-wording: made-up bill lines and treatments that only a model can place."""

import asyncio
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from claims_core.adjudication import BillLine, Question, Stay, Treatment
from claims_core.categories import LineCategory
from claims_core.citations import AnswerProposal, LineProposal
from claims_core.member import Member
from claims_core.ocr import OcrPage
from claims_core.policy import Ruleset
from claims_core.screening import screen
from claims_evals.budget import SpendGuard
from claims_evals.configs import RULESETS, CallCollector
from claims_evals.report_wording import write_report
from claims_evals.results import OFFICER, Tried
from claims_evals.wording import (
    Cases,
    LineCase,
    TreatmentCase,
    ask,
    load_cases,
    place_lines,
    run_cases,
)  # fmt: skip
from claims_infra.bills import InMemoryBillRegister
from claims_infra.errors import CacheMissError, LlmUnavailableError
from claims_infra.llm.gateway import LlmCall
from claims_infra.rulesets import load_rulebook
from claims_worker.context import Deps

BOOK = load_rulebook(RULESETS)
CASES = load_cases()
RULES = next(r for r in BOOK.rulesets if r.version == CASES.ruleset)
ADMITTED = date(2026, 11, 20)
# The accident question comes up in a policy's first 30 days, the exclusion question at any time.
FIRST_START = {Question.ACCIDENT: date(2026, 11, 10), Question.EXCLUSION: date(2020, 4, 1)}


@pytest.mark.parametrize("case", CASES.bill_lines, ids=lambda case: case.text)
def test_the_wording_table_does_not_know_the_bill_lines(case: LineCase) -> None:
    assert BOOK.terms.bill_line(case.text) is None


@pytest.mark.parametrize("case", CASES.treatments, ids=lambda case: case.diagnosis)
def test_the_treatments_raise_their_question(case: TreatmentCase) -> None:
    member = Member("smart", Decimal(500000), 40, FIRST_START[case.question])
    stay = Stay(ADMITTED, None, None, None, None)
    asked = screen(case.treatment(), member, stay, RULES, BOOK.terms).to_ask
    assert case.question in asked


def test_every_expected_answer_is_one_the_policy_allows() -> None:
    items = [f"non_payable ({item})" for item in RULES.non_payable.items]
    categories = [c.value for c in LineCategory if c is not LineCategory.NON_PAYABLE]
    assert {case.expect for case in CASES.bill_lines} <= {*items, *categories, OFFICER}
    answers = {
        Question.ACCIDENT: {"yes", "no", OFFICER},
        Question.EXCLUSION: {*(f"yes ({item})" for item in RULES.exclusions.items), "no", OFFICER},
    }
    for case in CASES.treatments:
        assert case.expect in answers[case.question]


class NoOcr:
    engine = "unused"

    def read(self, image: bytes) -> OcrPage:
        raise AssertionError("made-up wording has no pages to read")


class Model:
    """Gives the same scripted answer to everything, or is down."""

    def __init__(self, answer: LineProposal | AnswerProposal | None = None) -> None:
        self.answer = answer

    async def categorise(
        self, lines: Sequence[BillLine], ruleset: Ruleset
    ) -> list[LineProposal | None]:
        if self.answer is None:
            raise LlmUnavailableError("scripted outage", retryable=True)
        assert isinstance(self.answer, LineProposal)
        return [self.answer for _ in lines]

    async def interpret(
        self, question: Question, treatment: Treatment, ruleset: Ruleset
    ) -> AnswerProposal:
        if self.answer is None:
            raise LlmUnavailableError("scripted outage", retryable=True)
        assert isinstance(self.answer, AnswerProposal)
        return self.answer


SCAN = LineCase(text="MRI brain", expect="diagnostics")
CALLED_DIAGNOSTICS = LineProposal("diagnostics", None, "4.2", "consumables and diagnostics", 0.95)
CALLED_PHARMACY = LineProposal("pharmacy", None, "4.2", "Pharmacy", 0.95)
MADE_UP_QUOTE = LineProposal("diagnostics", None, "4.2", "scans are diagnostics", 0.95)


@pytest.mark.parametrize(
    ("answer", "after_check", "score"),
    [
        (CALLED_DIAGNOSTICS, "diagnostics", "right"),
        (CALLED_PHARMACY, "pharmacy", "wrong"),  # well cited, so nothing would have stopped it
        (MADE_UP_QUOTE, OFFICER, "left to an officer"),
        (None, OFFICER, "left to an officer"),
    ],
)
def test_a_bill_line_scores_by_what_the_claim_would_have_used(
    answer: LineProposal | None, after_check: str, score: str
) -> None:
    [tried] = asyncio.run(place_lines([SCAN], Model(answer), RULES))
    assert (tried.answer, tried.score) == (after_check, score)


TEAR = TreatmentCase(
    question=Question.ACCIDENT, diagnosis="Ligament tear", procedure="Repair", expect=OFFICER
)
EXEMPTION = "This does not apply to accidents."


@pytest.mark.parametrize(
    ("answer", "after_check", "score"),
    [
        (AnswerProposal(False, None, "3.1", EXEMPTION, 0.3), OFFICER, "right"),
        (AnswerProposal(False, None, "3.1", EXEMPTION, 0.9), "no", "wrong"),
        (None, OFFICER, "right"),
    ],
)
def test_a_question_nobody_can_settle_is_right_only_with_an_officer(
    answer: AnswerProposal | None, after_check: str, score: str
) -> None:
    [tried] = asyncio.run(ask(TEAR, Model(answer), RULES))
    assert (tried.answer, tried.score) == (after_check, score)


class Recorded(Model):
    """Replays the bill lines; the questions were never asked, or have run out of money."""

    async def interpret(
        self, question: Question, treatment: Treatment, ruleset: Ruleset
    ) -> AnswerProposal:
        raise CacheMissError("no recorded reply")


@pytest.mark.parametrize("cap", [None, Decimal(0)])
def test_a_case_nobody_asked_a_model_about_is_not_scored(cap: Decimal | None) -> None:
    model, collector = Recorded(CALLED_DIAGNOSTICS), CallCollector()
    deps = Deps(NoOcr(), None, BOOK, InMemoryBillRegister(), categoriser=model, interpreter=model)
    cases = Cases(ruleset=RULES.version, bill_lines=(SCAN,), treatments=(TEAR,))
    guard = SpendGuard(cap)
    guard.dearest_claim_usd = Decimal("0.01")  # with a cap of 0, nothing more may be asked
    tried = asyncio.run(run_cases(cases, deps, guard, collector))
    assert [one.score for one in tried][-1] == "not tried"


def test_the_report_counts_the_scores_of_each_task(tmp_path: Path) -> None:
    tried = [
        Tried("bill line", "MRI brain", "diagnostics", "diagnostics", 0.95, ""),
        Tried(
            "bill line", "Welcome kit", "non_payable (admission kit)", OFFICER, None, "no answer"
        ),
        Tried("accident", "Ligament tear; Repair", OFFICER, "no", 0.9, ""),
    ]
    call = LlmCall("interpret_clause", "gemini:x", "in", "v1", "ok", Decimal("0.01"), 2000)
    path = write_report(tried, [call], tmp_path, ADMITTED, "smart-2026.1", Decimal(88))
    text = path.read_text()
    assert path.name == "2026-11-20-wording.md"
    assert "| bill line | 2 | 1 | 1 | 0 | 0 |" in text
    assert "| accident | 1 | 0 | 0 | 1 | 0 |" in text
    assert "| interpret_clause | gemini:x | 1 | 0 | 0.88 | 2000 |" in text
