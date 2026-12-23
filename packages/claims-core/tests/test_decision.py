"""Decisions and reasons, in the insurer's own wording (gold set reasons)."""

from dataclasses import replace
from decimal import Decimal

from claims_core.adjudication import ClauseAnswer, Question
from claims_core.checks import QUERY_TEXT, Problem, ProblemCode
from claims_core.contract import Decision, FraudFlag
from claims_core.decision import decide, undecided
from claims_core.engine import adjudicate
from claims_core.signals import Signal, flags

SMALL = [("Room rent", "30000"), ("Pharmacy", "20000"), ("Gloves", "250")]
BIG_DEDUCTION = [("Room rent", "30000"), ("Pharmacy", "20000"), ("Toiletries", "6000")]
MISMATCH = Problem(ProblemCode.LINES_DIFFER_FROM_TOTAL, "bill.pdf#1", "x")
ALTERED_TOTAL = Signal(FraudFlag.TOTAL_MISMATCH, "1", QUERY_TEXT[MISMATCH.code][0], ())
COPIED_BILL = Signal(FraudFlag.DUPLICATE_BILL, "1", "Bill already presented with claim CLM-A", ())


def test_small_deductions_approve_and_large_ones_are_partial(make_claim) -> None:
    claim = make_claim(lines=SMALL, room=("Single room", "5000", 6), sum_insured="500000")
    outcome = decide(adjudicate(claim), claim)
    assert (outcome.decision, outcome.payable) == (Decision.APPROVE, Decimal(50000))
    assert outcome.reasons == ("Payable as per policy",)
    claim = make_claim(lines=BIG_DEDUCTION, room=("Single room", "5000", 6), sum_insured="500000")
    assert decide(adjudicate(claim), claim).decision is Decision.PARTIAL


def test_inconsistent_documents_query_but_keep_the_computed_payable(make_claim) -> None:
    claim = make_claim(lines=SMALL, room=("Single room", "5000", 6), sum_insured="500000")
    claim = replace(claim, problems=(MISMATCH, MISMATCH), signals=(ALTERED_TOTAL,))
    outcome = decide(adjudicate(claim), claim)
    assert (outcome.decision, outcome.payable) == (Decision.QUERY, Decimal(50000))
    assert outcome.reasons == (  # the insurer's wording, as in its gold set (CLM008), once
        "Bill total does not match its line items (clause 7.4)",
        "Payable as per policy",
    )


def test_a_fraud_signal_queries_the_claim_and_changes_no_amount(make_claim) -> None:
    clean = make_claim(lines=SMALL, room=("Single room", "5000", 6), sum_insured="500000")
    suspect = replace(clean, signals=(COPIED_BILL,))
    assert adjudicate(suspect) == adjudicate(clean)
    outcome = decide(adjudicate(suspect), suspect)
    assert (outcome.decision, outcome.payable) == (Decision.QUERY, Decimal(50000))
    assert outcome.reasons[0] == "Bill already presented with claim CLM-A (clause 7.4)"


def test_every_problem_has_words_for_the_officer() -> None:
    assert set(QUERY_TEXT) == set(ProblemCode)


def test_flags_are_reported_once_each_in_the_briefs_order() -> None:
    assert flags([ALTERED_TOTAL, COPIED_BILL, ALTERED_TOTAL]) == (
        FraudFlag.DUPLICATE_BILL, FraudFlag.TOTAL_MISMATCH,
    )  # fmt: skip


def test_a_failed_eligibility_rule_rejects_with_nothing_payable(make_claim) -> None:
    answer = ClauseAnswer(Question.EXCLUSION, True, "cosmetic treatment")
    claim = make_claim(lines=SMALL, answers={Question.EXCLUSION: answer})
    outcome = decide(adjudicate(claim), claim)
    assert (outcome.decision, outcome.payable) == (Decision.REJECT, Decimal(0))
    assert outcome.reasons == ("Excluded: cosmetic treatment (clause 5.2)",)
    assert "5.2" in outcome.clauses


def test_a_reject_on_inconsistent_documents_goes_to_an_officer(make_claim) -> None:
    answer = ClauseAnswer(Question.EXCLUSION, True, "cosmetic treatment")
    claim = make_claim(lines=SMALL, answers={Question.EXCLUSION: answer})
    problem = Problem(ProblemCode.DISCHARGE_BEFORE_ADMISSION, "ds.pdf#1", "x")
    outcome = decide(adjudicate(claim), replace(claim, problems=(problem,)))
    assert (outcome.decision, outcome.payable) == (Decision.QUERY, Decimal(0))
    assert len(outcome.reasons) == 2


def test_an_open_question_does_not_reopen_a_rejected_claim(make_claim) -> None:
    """Whatever the unknown line is, nothing is payable: an officer has nothing to settle."""
    answer = ClauseAnswer(Question.EXCLUSION, True, "cosmetic treatment")
    claim = make_claim(
        lines=[*SMALL, ("Mystery charge", "100")], answers={Question.EXCLUSION: answer}
    )
    outcome = decide(adjudicate(claim), claim)
    assert outcome.decision is Decision.REJECT
    assert outcome.reasons == ("Excluded: cosmetic treatment (clause 5.2)",)


def test_an_unplaced_line_queries_the_claim(make_claim) -> None:
    claim = make_claim(lines=[*SMALL, ("Mystery charge", "100")])
    assert decide(adjudicate(claim), claim).decision is Decision.QUERY


def test_an_unknown_plan_is_undecided_and_still_reports_the_documents() -> None:
    outcome = undecided("Plan could not be determined", (MISMATCH,), (COPIED_BILL,))
    assert (outcome.decision, outcome.payable) == (Decision.QUERY, Decimal(0))
    assert outcome.reasons == (
        "Plan could not be determined",
        "Bill total does not match its line items (clause 7.4)",
        "Bill already presented with claim CLM-A (clause 7.4)",
    )
