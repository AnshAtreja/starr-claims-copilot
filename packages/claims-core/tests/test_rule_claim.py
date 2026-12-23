"""Claim-level rules: the 4.3 sub-limit, 6.1 co-pay and the 1.3 sum insured cap."""

from dataclasses import replace
from decimal import Decimal

import pytest

from claims_core.adjudication import FindingKind, Question
from claims_core.citations import AnswerProposal, verify_answer
from claims_core.rules import co_pay, sub_limits, sum_insured
from claims_core.rules.state import Working


def totalled(claim, total: str) -> Working:
    return replace(Working.start(claim), total=Decimal(total))


def test_cataract_is_capped_per_eye_after_other_deductions(make_claim) -> None:
    claim = make_claim(diagnosis="Cataract", icd10="H25.9")
    state = sub_limits.apply(totalled(claim, "100778"))
    assert state.total == Decimal(40000)
    assert (state.steps[-1].note, state.steps[-1].clause_id) == (
        "Cataract sub-limit INR 40,000", "4.3",
    )  # fmt: skip


def test_both_eyes_double_the_cataract_sub_limit(make_claim) -> None:
    claim = make_claim(diagnosis="Bilateral cataract", icd10="H25.9")
    assert sub_limits.apply(totalled(claim, "100000")).total == Decimal(80000)


def test_a_cataract_under_the_cap_is_unchanged_and_says_so(make_claim) -> None:
    state = sub_limits.apply(totalled(make_claim(procedure="Phacoemulsification"), "35000"))
    assert state.total == Decimal(35000)
    assert "within" in state.steps[-1].note


@pytest.mark.parametrize("named", ["cataract", "Cataract"])
def test_a_cataract_only_a_model_recognises_is_capped_too(make_claim, named) -> None:
    claim = make_claim(diagnosis="Clouded natural lens, right eye")
    quote = "Treatment of cataract, inguinal hernia, knee replacement"
    proposal = AnswerProposal(True, named, "3.2", quote, 0.95)
    answer = verify_answer(Question.LISTED_CONDITION, proposal, claim.ruleset)
    claim = replace(claim, answers={answer.question: answer})
    assert sub_limits.apply(totalled(claim, "65000")).total == Decimal(40000)


def test_other_treatments_have_no_sub_limit(make_claim) -> None:
    assert sub_limits.apply(totalled(make_claim(), "500000")).steps == ()


def test_smart_co_pay_starts_at_61_at_admission(make_claim) -> None:
    assert co_pay.apply(totalled(make_claim(age=61), "36000")).total == Decimal(32400)
    young = co_pay.apply(totalled(make_claim(age=60), "36000"))
    assert young.total == Decimal(36000)
    assert young.steps[-1].note.startswith("No co-pay")


def test_an_unknown_age_leaves_an_age_based_co_pay_to_an_officer(make_claim) -> None:
    state = co_pay.apply(totalled(make_claim(age=None), "36000"))
    assert [f.kind for f in state.findings] == [FindingKind.OFFICER]


def test_senior_co_pay_is_20_percent_on_every_claim(make_claim) -> None:
    state = co_pay.apply(totalled(make_claim("senior", age=None), "30000"))  # age not needed
    assert state.total == Decimal(24000)
    assert (state.steps[-1].note, state.steps[-1].clause_id) == ("Co-pay 20%", "6.1")


def test_the_co_pay_result_is_rounded_half_up(make_claim) -> None:
    assert co_pay.apply(totalled(make_claim(age=65), "1005")).total == Decimal(905)  # 904.5


def test_family_has_no_co_pay(make_claim) -> None:
    assert co_pay.apply(totalled(make_claim("family", age=70), "50000")).steps == ()


def test_the_payable_never_exceeds_the_sum_insured(make_claim) -> None:
    state = sum_insured.apply(totalled(make_claim(sum_insured="300000"), "450000"))
    assert state.total == Decimal(300000)
    assert state.steps[-1].clause_id == "1.3"
    unknown = sum_insured.apply(totalled(make_claim(sum_insured=None), "450000"))
    assert [f.kind for f in unknown.findings] == [FindingKind.NOTE]
