"""The member and adjudicate stages: the wording table first, models only for what it cannot
settle, every model answer verified, and a model outage sends work to an officer, not to failure."""

import asyncio
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from claims_core.adjudication import BillLine, Question, Treatment
from claims_core.citations import AnswerProposal, LineProposal
from claims_core.contract import Decision, DocType
from claims_core.member import PolicyRecord
from claims_core.policy import Ruleset
from claims_core.readings import reading_from_text
from claims_core.resolve import resolve_claim
from claims_core.unanswered import NO_ANSWER
from claims_infra.bills import InMemoryBillRegister
from claims_infra.errors import CoreUnavailableError, LlmUnavailableError
from claims_infra.rulesets import load_rulebook
from claims_worker.context import ClaimRun, Deps, StageContext
from claims_worker.stages import adjudicate, member

BOOK = load_rulebook(Path(__file__).resolve().parents[3] / "rulesets")
STANDARD = [("Room rent", "36,000.00"), ("Pharmacy", "9,000.00"), ("Diagnostics", "4,000.00")]
DIET_QUOTE = "diet charges for attendant"


class FakeOcr:
    engine = "unused"

    def read(self, image: bytes) -> object:
        raise AssertionError("the adjudication stages never read pages")


class Categoriser:
    def __init__(self, answer: LineProposal | None = None, *, down: bool = False) -> None:
        self.answer, self.down = answer, down
        self.calls: list[list[str]] = []

    async def categorise(
        self, lines: Sequence[BillLine], ruleset: Ruleset
    ) -> list[LineProposal | None]:
        self.calls.append([line.description for line in lines])
        if self.down:
            raise LlmUnavailableError("scripted outage", retryable=True)
        return [self.answer for _ in lines]


NO_ANSWERS = {
    Question.LISTED_CONDITION: AnswerProposal(False, None, "3.2", "kidney stones", 0.9),
    Question.ACCIDENT: AnswerProposal(False, None, "3.1", "does not apply to accidents", 0.9),
}


class Interpreter:
    """Answers each clause question with a cited "no"."""

    def __init__(self) -> None:
        self.asked: list[Question] = []

    async def interpret(
        self, question: Question, treatment: Treatment, ruleset: Ruleset
    ) -> AnswerProposal:
        self.asked.append(question)
        return NO_ANSWERS[question]


class Policies:
    """The core system: knows every policy, unless it is told to know none or to be down."""

    def __init__(self, first_start: date = date(2020, 4, 1), *, member: str = "Nisha Karve",
                 known: bool = True, down: bool = False) -> None:  # fmt: skip
        self.first_start, self.member, self.known, self.down = first_start, member, known, down

    async def policy(self, policy_number: str) -> PolicyRecord | None:
        if self.down:
            raise CoreUnavailableError("scripted outage")
        if not self.known:
            return None
        return PolicyRecord(policy_number, "SMART", self.member, 40, "F",
                            date(1986, 5, 1), Decimal(1000000), self.first_start)  # fmt: skip


def claim(
    lines: list[tuple[str, str]],
    *,
    plan: str | None = "Starr Smart Health",
    diagnosis: str = "Dengue fever (A90)",
    stay: tuple[str | None, str | None] = ("2026-11-21", "2026-11-27"),
) -> ClaimRun:
    total = f"{sum(Decimal(a.replace(',', '')) for _, a in lines):,.2f}"
    dates = {"admission_date": stay[0], "discharge_date": stay[1]}
    readings = [
        reading_from_text("bill.png#1", DocType.BILL, {
            "hospital": "City Care Hospital", "printed_total": total, "room_type": "Single room",
            "room_rate": "6,000.00", "room_days": "6", **dates,
        }, tuple(lines)),
        reading_from_text("summary.png#1", DocType.DISCHARGE_SUMMARY, {
            "patient_name": "Nisha Karve", "diagnosis": diagnosis, "age": "40", **dates,
        }),
    ]  # fmt: skip
    if plan is not None:
        card = {"plan": plan, "sum_insured": "10,00,000", "dob": "1986-05-01"}
        readings.append(reading_from_text("card.png#1", DocType.ID_CARD, card))
    run = ClaimRun("CLM-T2", [], "STH0000000")
    run.facts = resolve_claim(readings)
    return run


def run_stages(run: ClaimRun, **deps: object) -> ClaimRun:
    everything = Deps(FakeOcr(), None, BOOK, InMemoryBillRegister(), **deps)  # type: ignore[arg-type]
    ctx = StageContext(run, everything)

    async def both() -> None:
        await member.run(ctx)
        await adjudicate.run(ctx)

    asyncio.run(both())
    return run


def test_familiar_lines_are_priced_without_any_model_call() -> None:
    categoriser = Categoriser()
    run = run_stages(claim(STANDARD), categoriser=categoriser)
    assert run.outcome is not None
    assert (run.outcome.decision, run.outcome.payable) == (Decision.APPROVE, Decimal(49000))
    assert categoriser.calls == []
    assert run.model_calls == {}
    assert run.claim_input is not None
    assert run.claim_input.ruleset.version == "smart-2026.1"


def test_an_unfamiliar_line_is_placed_by_a_verified_model_answer() -> None:
    answer = LineProposal("non_payable", DIET_QUOTE, "5.1", DIET_QUOTE, 0.92)
    categoriser = Categoriser(answer)
    run = run_stages(claim([*STANDARD, ("Bystander food & beverages", "450.00")]),
                     categoriser=categoriser)  # fmt: skip
    assert categoriser.calls == [["Bystander food & beverages"]]  # only the line it needed
    assert run.adjudication is not None
    placed = run.adjudication.lines[-1]
    assert (placed.line.source, placed.payable) == ("model (verified)", Decimal(0))
    assert run.outcome is not None
    assert run.outcome.decision is Decision.APPROVE
    assert run.model_calls == {"categorise_lines": 1}


def test_a_model_answer_that_fails_its_check_goes_to_an_officer() -> None:
    made_up = LineProposal("non_payable", "attendant meals", "5.1", "attendant meals", 0.99)
    run = run_stages(claim([*STANDARD, ("Bystander food & beverages", "450.00")]),
                     categoriser=Categoriser(made_up))  # fmt: skip
    assert run.outcome is not None
    assert run.outcome.decision is Decision.QUERY
    assert run.outcome.payable == Decimal(49450)  # still computed, with the line as billed
    assert any("the quote is not in clause 5.1" in reason for reason in run.outcome.reasons)


def test_a_model_outage_sends_the_line_to_an_officer_and_the_claim_still_finishes() -> None:
    run = run_stages(claim([*STANDARD, ("Bystander food & beverages", "450.00")]),
                     categoriser=Categoriser(down=True))  # fmt: skip
    assert run.outcome is not None
    assert run.outcome.decision is Decision.QUERY
    assert any(NO_ANSWER in reason for reason in run.outcome.reasons)


def test_without_a_readable_plan_the_claim_is_undecided() -> None:
    run = run_stages(claim(STANDARD, plan=None))
    assert run.outcome is not None
    assert (run.outcome.decision, run.outcome.payable) == (Decision.QUERY, Decimal(0))
    assert run.outcome.reasons == (adjudicate.NO_PLAN,)
    assert run.claim_input is None


def test_a_young_policy_raises_clause_questions_and_a_verified_illness_rejects() -> None:
    interpreter = Interpreter()
    run = run_stages(claim(STANDARD), interpreter=interpreter,
                     policies=Policies(first_start=date(2026, 11, 10)))  # fmt: skip
    # 11 days into cover: both waiting periods apply, and the table cannot settle dengue
    assert interpreter.asked == [Question.LISTED_CONDITION, Question.ACCIDENT]
    assert run.outcome is not None
    assert (run.outcome.decision, run.outcome.payable) == (Decision.REJECT, Decimal(0))
    assert run.outcome.clauses == ("3.1",)
    assert run.member is not None
    assert run.member.sources["first_policy_start"] == "core"


def test_an_injury_is_settled_by_the_table_without_asking_the_model() -> None:
    interpreter = Interpreter()
    run = run_stages(claim(STANDARD, diagnosis="Fracture of radius (S52.5)"),
                     interpreter=interpreter, policies=Policies(date(2026, 11, 10)))  # fmt: skip
    assert interpreter.asked == [Question.LISTED_CONDITION]  # the accident needs no model
    assert run.outcome is not None
    assert run.outcome.decision is Decision.APPROVE


def test_a_listed_condition_on_a_new_policy_is_rejected_without_asking_the_model() -> None:
    """A hernia 11 days into cover: whether it was an accident could change nothing."""
    interpreter = Interpreter()
    run = run_stages(claim(STANDARD, diagnosis="Inguinal hernia (K40.9)"),
                     interpreter=interpreter, policies=Policies(date(2026, 11, 10)))  # fmt: skip
    assert interpreter.asked == []
    assert run.outcome is not None
    assert (run.outcome.decision, run.outcome.payable) == (Decision.REJECT, Decimal(0))
    assert run.outcome.reasons == (
        "Specific waiting period: inguinal hernia within 24 months of cover (clause 3.2)",
    )


def test_an_old_policy_asks_no_clause_questions() -> None:
    interpreter = Interpreter()
    run_stages(claim(STANDARD), interpreter=interpreter, policies=Policies(date(2020, 4, 1)))
    assert interpreter.asked == []


# --- What the core system says about the policy ---


def test_a_core_that_is_down_changes_no_decision_and_is_noted() -> None:
    run = run_stages(claim(STANDARD), policies=Policies(down=True))
    assert run.outcome is not None
    assert (run.outcome.decision, run.outcome.payable) == (Decision.APPROVE, Decimal(49000))
    assert run.member is not None
    assert run.member.notes[0].startswith("the core system did not answer")
    assert run.adjudication is not None
    assert [f.clause_id for f in run.adjudication.findings] == ["3.1", "3.2"]  # not verified


def test_an_unknown_policy_is_queried_with_the_amount_still_worked_out() -> None:
    run = run_stages(claim(STANDARD), policies=Policies(known=False))
    assert run.outcome is not None
    assert (run.outcome.decision, run.outcome.payable) == (Decision.QUERY, Decimal(49000))
    assert run.outcome.reasons[0] == "The core system has no policy with this number"


def test_somebody_elses_policy_is_queried() -> None:
    run = run_stages(claim(STANDARD), policies=Policies(member="Kishor Bhosale"))
    assert run.outcome is not None
    assert run.outcome.decision is Decision.QUERY
    assert run.outcome.reasons[0] == "The policy is another member's in the core system"


def test_an_unknown_policy_is_told_even_when_no_plan_could_be_read() -> None:
    run = run_stages(claim(STANDARD, plan=None), policies=Policies(known=False))
    assert run.outcome is not None
    assert run.outcome.reasons == (
        adjudicate.NO_PLAN, "The core system has no policy with this number",
    )  # fmt: skip


class Hospitals:
    """What officers have said about hospitals."""

    def __init__(self, known: dict[str, bool]) -> None:
        self.known, self.asked = known, 0

    async def in_network(self, hospital: str) -> bool | None:
        self.asked += 1
        return self.known.get(hospital)


NEXT_YEAR = ("2027-01-01", "2027-01-07")


@pytest.mark.parametrize(
    ("said", "known", "expected", "said_by"),
    [
        (False, {}, 41650, None),  # 49,000 less 15%
        (False, {"City Care Hospital": True}, 41650, None),  # the request is about this claim
        (None, {"City Care Hospital": False}, 41650, "hospital"),
        (None, {"City Care Hospital": True}, 49000, "hospital"),
        (True, {}, 49000, None),
    ],
)
def test_the_network_is_as_the_request_says_else_as_is_known_about_the_hospital(
    said: bool | None, known: dict[str, bool], expected: int, said_by: str | None
) -> None:
    run, hospitals = claim(STANDARD, stay=NEXT_YEAR), Hospitals(known)
    run.network = said
    run_stages(run, hospitals=hospitals)
    assert run.outcome is not None
    assert (run.outcome.payable, run.network_from) == (Decimal(expected), said_by)
    assert hospitals.asked == (said is None)


@pytest.mark.parametrize("deps", [{"hospitals": Hospitals({})}, {}], ids=["unknown", "no records"])
def test_a_hospital_nobody_has_spoken_about_is_a_question_for_the_officer(
    deps: dict[str, Hospitals],
) -> None:
    run = run_stages(claim(STANDARD, stay=NEXT_YEAR), **deps)
    assert run.outcome is not None
    assert (run.outcome.decision, run.outcome.payable) == (Decision.QUERY, Decimal(49000))
    assert "not known if the hospital is in the network" in run.outcome.reasons[0]
    assert run.network is None


def test_a_claim_admitted_in_2026_is_never_a_question_about_the_network() -> None:
    run = run_stages(claim(STANDARD, stay=("2026-12-31", "2027-01-06")))
    assert run.outcome is not None
    assert (run.outcome.decision, run.outcome.payable) == (Decision.APPROVE, Decimal(49000))
    assert run.outcome.reasons == ("Payable as per policy",)


@pytest.mark.parametrize(
    ("stay", "received", "version"),
    [
        (("2026-12-31", "2027-01-02"), date(2027, 1, 5), "smart-2026.1"),
        ((None, "2026-12-31"), date(2027, 1, 5), "smart-2026.1"),  # so it was admitted before 2027
        ((None, None), date(2026, 12, 28), "smart-2026.1"),
        ((None, None), date(2027, 1, 5), "smart-2027.1"),
    ],
)
def test_without_an_admission_date_the_nearest_date_we_have_chooses_the_rules(
    stay: tuple[str | None, str | None], received: date, version: str
) -> None:
    run = claim(STANDARD, stay=stay)
    run.received_on = received
    run_stages(run)
    assert run.adjudication is not None
    assert run.adjudication.ruleset_version == version
    assert run.outcome is not None
    if stay[0] is None:
        assert run.outcome.decision is Decision.QUERY
