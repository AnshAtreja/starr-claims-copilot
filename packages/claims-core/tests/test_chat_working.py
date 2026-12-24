"""The working has, ready made, every sum and count that an officer may ask the chat for."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from claims_core.adjudication import ClaimInput, ClauseAnswer, Question
from claims_core.chat.working import DraftRecord, Fact, describe
from claims_core.checks import Problem, ProblemCode
from claims_core.contract import Decision, FraudFlag
from claims_core.decision import decide
from claims_core.engine import adjudicate
from claims_core.signals import Evidence, Signal

BILL = [
    ("Room rent", "108000.00"), ("Nursing charges", "4800.00"), ("Doctor visit charges", "7200.00"),
    ("Pharmacy", "11100.00"), ("Diagnostics", "4800.00"), ("Consumables", "1200.00"),
    ("Admission kit", "1200.00"), ("Cosmetic charges", "400.00"), ("Attendant charges", "600.00"),
]  # fmt: skip
FACTS = (
    Fact("admission_date", "2026-11-21", "from the discharge summary; also on the bill"),
    Fact("discharge_date", "2026-11-27", "from the discharge summary; also on the bill"),
    Fact("sum_insured", "1000000", "from the ID card"),
    Fact("procedure", None, "not found on any document"),
)


TOTAL_DIFFERS = Problem(
    ProblemCode.LINES_DIFFER_FROM_TOTAL, "bill.pdf#1",
    "the lines add up to INR 57,250, the printed total is INR 97,250",
)  # fmt: skip


def draft_of(claim: ClaimInput) -> DraftRecord:
    result = adjudicate(claim)
    outcome = decide(result, claim)
    return DraftRecord(
        outcome.decision, outcome.payable, outcome.reasons, FACTS, claim.problems, claim.signals,
        claim.ruleset, claim.member, result,
    )  # fmt: skip


def test_clm003_is_explained_to_the_rupee(make_claim) -> None:
    working = describe(draft_of(make_claim("smart", BILL)))
    assert working[0] == (
        "The draft decision is partial: INR 83,767 is payable of INR 1,39,300 billed, "
        "so INR 55,533 is not paid."
    )
    assert working[1].startswith("Less than 95% of the bill is payable, so the claim is partial")
    assert [sentence for sentence in working if " takes " in sentence or " take " in sentence] == [
        "The rules take INR 55,533 off: INR 48,000 off Room rent (clause 4.1), INR 2,133 off "
        "Nursing charges (clause 4.2), INR 3,200 off Doctor visit charges (clause 4.2), INR 1,200 "
        "off Admission kit (clause 5.1), INR 400 off Cosmetic charges (clause 5.1), INR 600 off "
        "Attendant charges (clause 5.1).",
        "Clause 4.2 takes INR 5,333 off: INR 2,133 off Nursing charges, INR 3,200 off Doctor visit "
        "charges.",
        "Clause 5.1 takes INR 2,200 off: INR 1,200 off Admission kit, INR 400 off Cosmetic "
        "charges, INR 600 off Attendant charges.",
    ]
    assert "Length of stay: 6 days, from 2026-11-21 to 2026-11-27." in working
    assert "Sum insured: INR 10,00,000, from the ID card." in working
    assert "Procedure: not found on any document." in working
    assert (
        "Nursing charges: billed INR 4,800, payable INR 2,667. Clause 4.2: nursing charges paid in "
        "the proportion INR 10,000 / INR 18,000. Rounded to whole rupees, half-up."
    ) in working


def test_steps_on_the_whole_claim_say_from_what_to_what(make_claim) -> None:
    claim = make_claim("senior", [("Pharmacy", "10000")], room=("Ward", "2000", 1), age=70)
    working = describe(draft_of(claim))
    assert "The rules take INR 2,000 off: Co-pay 20% (clause 6.1)." in working
    assert "Clause 6.1: Co-pay 20%. INR 10,000 becomes INR 8,000." in working


@pytest.mark.parametrize(("age", "co_pay"), [(64, "Co-pay 10%."), (60, "No co-pay: under 61")])
def test_a_co_pay_by_age_is_given_with_both_ages(make_claim, age: int, co_pay: str) -> None:
    claim = make_claim("smart", [("Pharmacy", "1000")], room=None, age=age)
    working = describe(draft_of(claim))
    assert (
        "Clause 6.1: the co-pay of 10% is for members aged 61 or more at admission, and this one "
        f"is {age}."
    ) in working
    assert any(sentence.startswith(f"Clause 6.1: {co_pay}") for sentence in working)


def test_where_nothing_is_taken_off_nothing_is_said_to_be(make_claim) -> None:
    claim = make_claim("smart", [("Pharmacy", "1000.40"), ("Diagnostics", "500")], room=None)
    working = describe(draft_of(claim))
    assert not any(sentence.startswith("The rules take") for sentence in working)  # paise are none
    whole = describe(draft_of(make_claim("smart", [("Pharmacy", "1000")], room=None)))
    assert whole[0] == "The draft decision is approve: INR 1,000 is payable of INR 1,000 billed."
    assert not any("95%" in sentence for sentence in whole)


def test_a_claim_approved_with_a_small_cut_says_why_it_is_not_partial(make_claim) -> None:
    claim = make_claim("smart", [("Pharmacy", "10000"), ("Gloves", "400")], room=None)
    working = describe(draft_of(claim))
    assert working[:2] == (
        "The draft decision is approve: INR 10,000 is payable of INR 10,400 billed, so INR 400 is "
        "not paid.",
        "At least 95% of the bill is payable, so the claim is approved and not partial.",
    )
    assert "The rules take INR 400 off Gloves (clause 5.1)." in working


def test_no_sentence_alone_makes_a_claim_payable_that_a_clause_rules_out(make_claim) -> None:
    listed = ClauseAnswer(Question.LISTED_CONDITION, True, "knee replacement")
    claim = make_claim(
        "senior", [("Implants", "85000"), ("Gloves", "600")], room=None, age=70,
        first_start=date(2025, 11, 30), answers={Question.LISTED_CONDITION: listed},
    )  # fmt: skip
    working = describe(draft_of(claim))
    assert working[2] == (
        "If clause 3.2 did not rule the claim out, INR 68,000 would be payable, after INR 600 off "
        "Gloves (clause 5.1), INR 17,000 off: Co-pay 20% (clause 6.1)."
    )
    assert "Implants: billed INR 85,000." in working
    payable = [sentence for sentence in working if "payable" in sentence]
    assert [sentence.split(":")[0] for sentence in payable] == [
        "The draft decision is reject", working[2].split(":")[0], "Not payable, clause 3.2",
    ]  # fmt: skip


def test_waiting_periods_are_given_with_their_last_day(make_claim) -> None:
    claim = make_claim("smart", BILL, first_start=date(2025, 1, 31))
    working = describe(draft_of(claim))
    assert (
        "Clause 3.1: the waiting period of 30 days from the first policy start on 2025-01-31 ends "
        "on 2025-03-02, and the admission on 2026-11-21 is outside it."
    ) in working
    assert (
        "Clause 3.2: the waiting period of 24 months from the first policy start on 2025-01-31 "
        "ends on 2027-01-31, and the admission on 2026-11-21 is inside it."
    ) in working


def test_what_is_left_for_an_officer_and_flags_are_in_it(make_claim) -> None:
    signal = Signal(
        FraudFlag.TOTAL_MISMATCH, "1", "Bill total does not match its line items",
        (Evidence("line items add up to", "INR 57,250"), Evidence("printed total", "INR 97,250")),
    )  # fmt: skip
    claim = make_claim("smart", [("Mystery item", "500")], room=None)
    working = describe(draft_of(replace(claim, problems=(TOTAL_DIFFERS,), signals=(signal,))))
    assert working[0] == (
        "The draft decision is query: something is left for an officer to settle. If that changes "
        "nothing, INR 500 of the INR 500 billed would be payable."
    )
    assert "Mystery item: billed INR 500, payable INR 500, and an officer has to place it." in (
        working
    )
    assert any(sentence.startswith("Left for an officer: line 1 on page") for sentence in working)
    assert [sentence for sentence in working if "does not match" in sentence][1:] == [
        "Left for an officer, clause 7.4: Bill total does not match its line items (flag "
        "total_mismatch). Evidence: line items add up to: INR 57,250; printed total: INR 97,250.",
    ]


def test_a_doubt_that_is_no_flag_comes_with_what_it_rests_on(make_claim) -> None:
    unknown = Problem(ProblemCode.POLICY_NOT_FOUND, None, "no such policy")
    claim = make_claim("smart", [("Pharmacy", "500")], room=None)
    working = describe(draft_of(replace(claim, problems=(TOTAL_DIFFERS, unknown))))
    assert working[-2:] == (
        "Left for an officer, clause 7.4: Bill total does not match its line items: the lines add "
        "up to INR 57,250, the printed total is INR 97,250.",
        "Left for an officer: The core system has no policy with this number: no such policy.",
    )


def test_without_a_ruleset_there_is_nothing_worked_out(make_claim) -> None:
    impossible = (
        Fact("admission_date", "2026-11-21", "x"),
        Fact("discharge_date", "2026-11-1", "x"),
    )
    draft = DraftRecord(Decision.QUERY, Decimal(0), ("the plan is not known",), impossible)
    assert describe(draft)[:2] == (
        "The draft decision is query: no amount was worked out.",
        "Reasons for the draft decision: the plan is not known.",
    )
    assert not any(sentence.startswith("Length of stay") for sentence in describe(draft))
