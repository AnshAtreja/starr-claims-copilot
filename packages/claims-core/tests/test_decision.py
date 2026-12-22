"""Decisions and reasons, in the insurer's own wording (gold set reasons)."""

from decimal import Decimal

from claims_core.adjudication import ClauseAnswer, Question
from claims_core.checks import Problem, ProblemCode
from claims_core.contract import Decision
from claims_core.decision import decide, undecided
from claims_core.engine import adjudicate

SMALL = [("Room rent", "30000"), ("Pharmacy", "20000"), ("Gloves", "250")]
BIG_DEDUCTION = [("Room rent", "30000"), ("Pharmacy", "20000"), ("Toiletries", "6000")]


def test_small_deductions_approve_and_large_ones_are_partial(make_claim) -> None:
    claim = make_claim(lines=SMALL, room=("Single room", "5000", 6), sum_insured="500000")
    outcome = decide(adjudicate(claim), (), claim.ruleset)
    assert (outcome.decision, outcome.payable) == (Decision.APPROVE, Decimal(50000))
    assert outcome.reasons == ("Payable as per policy",)
    claim = make_claim(lines=BIG_DEDUCTION, room=("Single room", "5000", 6), sum_insured="500000")
    assert decide(adjudicate(claim), (), claim.ruleset).decision is Decision.PARTIAL


def test_inconsistent_documents_query_but_keep_the_computed_payable(make_claim) -> None:
    claim = make_claim(lines=SMALL, room=("Single room", "5000", 6), sum_insured="500000")
    problems = [Problem(ProblemCode.LINES_DIFFER_FROM_TOTAL, "bill.pdf#1", "x")] * 2
    outcome = decide(adjudicate(claim), problems, claim.ruleset)
    assert (outcome.decision, outcome.payable) == (Decision.QUERY, Decimal(50000))
    assert outcome.reasons == (  # the insurer's wording, as in its gold set (CLM008)
        "Bill total does not match its line items (clause 7.4)",
        "Payable as per policy",
    )


def test_a_failed_eligibility_rule_rejects_with_nothing_payable(make_claim) -> None:
    answer = ClauseAnswer(Question.EXCLUSION, True, "cosmetic treatment")
    claim = make_claim(lines=SMALL, answers={Question.EXCLUSION: answer})
    outcome = decide(adjudicate(claim), (), claim.ruleset)
    assert (outcome.decision, outcome.payable) == (Decision.REJECT, Decimal(0))
    assert outcome.reasons == ("Excluded: cosmetic treatment (clause 5.2)",)
    assert "5.2" in outcome.clauses


def test_a_reject_on_inconsistent_documents_goes_to_an_officer(make_claim) -> None:
    answer = ClauseAnswer(Question.EXCLUSION, True, "cosmetic treatment")
    claim = make_claim(lines=SMALL, answers={Question.EXCLUSION: answer})
    problems = [Problem(ProblemCode.DISCHARGE_BEFORE_ADMISSION, "ds.pdf#1", "x")]
    outcome = decide(adjudicate(claim), problems, claim.ruleset)
    assert (outcome.decision, outcome.payable) == (Decision.QUERY, Decimal(0))
    assert len(outcome.reasons) == 2


def test_an_unplaced_line_queries_the_claim(make_claim) -> None:
    claim = make_claim(lines=[*SMALL, ("Mystery charge", "100")])
    assert decide(adjudicate(claim), (), claim.ruleset).decision is Decision.QUERY


def test_an_unknown_plan_is_undecided() -> None:
    outcome = undecided("Plan could not be determined")
    assert (outcome.decision, outcome.payable) == (Decision.QUERY, Decimal(0))
