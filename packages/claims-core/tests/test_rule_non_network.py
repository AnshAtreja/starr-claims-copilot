"""CR-001, part 2: the co-pay for treatment at a hospital outside the network."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from claims_core.adjudication import ClauseAnswer, FindingKind, Question
from claims_core.contract import Decision
from claims_core.decision import decide
from claims_core.engine import adjudicate
from claims_core.rules import CLAIM_RULES
from claims_core.rules.state import Working

FIRST_DAY = date(2027, 1, 1)


def priced(claim, total: str) -> Working:
    """The claim after its total rules, for an amount that every other deduction has left."""
    state = replace(Working.start(claim), total=Decimal(total))
    for rule in CLAIM_RULES:
        state = rule(state)
    return state


def test_the_clients_example_pays_35000(make_claim) -> None:
    state = priced(make_claim("senior", admission=FIRST_DAY, network=False, age=70), "50000")
    assert [(s.rule_id, s.clause_id, s.note, s.after) for s in state.steps] == [
        ("CO_PAY", "6.1", "Co-pay 20%", Decimal(40000)),
        ("NON_NETWORK_CO_PAY", "CR-001.2", "Non-network co-pay 15%, of which 10% counts: co-pay is "
         "at most 30% in total", Decimal(35000)),
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("plan", "age", "inside", "outside"),
    [
        ("smart", 60, 10000, 8500),
        ("smart", 61, 9000, 7500),  # 10% + 15% of the same amount, not 15% of what is left
        ("family", 70, 10000, 8500),
        ("senior", 70, 8000, 7000),  # 20% + 15%, limited to 30%
    ],
)
def test_it_comes_on_top_of_the_plans_own_co_pay(
    make_claim, plan: str, age: int, inside: int, outside: int
) -> None:
    for network, expected in ((True, inside), (False, outside)):
        claim = make_claim(plan, admission=FIRST_DAY, network=network, age=age)
        assert priced(claim, "10000").total == Decimal(expected)


@pytest.mark.parametrize("plan", ["smart", "family", "senior"])
@pytest.mark.parametrize("network", [True, False, None])
def test_until_the_end_of_2026_the_network_makes_no_difference(
    make_claim, plan: str, network: bool | None
) -> None:
    last_day = date(2026, 12, 31)
    told = priced(make_claim(plan, admission=last_day, network=network, age=70), "10000")
    untold = priced(make_claim(plan, admission=last_day, age=70), "10000")
    assert (told.total, told.steps, told.findings) == (untold.total, untold.steps, untold.findings)


def test_it_is_taken_after_the_sub_limit_and_before_the_sum_insured_cap(make_claim) -> None:
    cataract = make_claim("senior", admission=FIRST_DAY, network=False, age=70, icd10="H25.9")
    assert priced(cataract, "90000").total == Decimal(21000)  # 30% off the 30,000 sub-limit
    large = make_claim("senior", admission=FIRST_DAY, network=False, age=70, sum_insured="300000")
    assert priced(large, "400000").total == Decimal(280000)  # not 30% off the 300,000 cap


def test_the_result_is_rounded_once_half_up(make_claim) -> None:
    claim = make_claim(admission=FIRST_DAY, network=False, age=65)
    assert priced(claim, "1002").total == Decimal(752)  # 751.5


def test_an_unknown_network_asks_an_officer_and_leaves_the_amount(make_claim) -> None:
    claim = make_claim(lines=[("Pharmacy", "10000")], room=None, admission=FIRST_DAY)
    result = adjudicate(claim)
    (question,) = [f for f in result.findings if f.kind is FindingKind.OFFICER]
    assert (question.rule_id, question.clause_id) == ("NON_NETWORK_CO_PAY", "CR-001.2")
    outcome = decide(result, claim)
    assert (outcome.decision, outcome.payable) == (Decision.QUERY, Decimal(10000))
    assert outcome.reasons == (
        "it is not known if the hospital is in the network, so its 15% co-pay is open"
        " (clause CR-001.2)",
        "Inpatient claim",
        "Payable as per policy",
    )


def test_nobody_is_asked_about_the_network_of_a_claim_that_is_not_covered(make_claim) -> None:
    cosmetic = ClauseAnswer(Question.EXCLUSION, True, "cosmetic treatment")
    claim = make_claim(lines=[("Pharmacy", "10000")], room=None, admission=FIRST_DAY,
                       answers={cosmetic.question: cosmetic})  # fmt: skip
    outcome = decide(adjudicate(claim), claim)
    assert outcome.decision is Decision.REJECT
    assert outcome.reasons == ("Excluded: cosmetic treatment (clause 5.2)", "Inpatient claim")


def test_the_reasons_name_both_co_pays_and_the_clauses_they_rest_on(make_claim) -> None:
    claim = make_claim("senior", [("Pharmacy", "50000")], room=None, admission=FIRST_DAY,
                       network=False, age=70, discharge=date(2027, 1, 4))  # fmt: skip
    outcome = decide(adjudicate(claim), claim)
    assert (outcome.decision, outcome.payable) == (Decision.PARTIAL, Decimal(35000))
    assert outcome.clauses == ("6.1", "CR-001.2")
    assert outcome.reasons == (
        "Inpatient claim",
        "Co-pay 20% (clause 6.1)",
        "Non-network co-pay 15%, of which 10% counts: co-pay is at most 30% in total"
        " (clause CR-001.2)",
    )


def test_an_unknown_age_still_leaves_the_other_co_pay_to_be_taken(make_claim) -> None:
    state = priced(make_claim(admission=FIRST_DAY, network=False, age=None), "10000")
    assert state.total == Decimal(8500)
    assert [f.rule_id for f in state.findings if f.kind is FindingKind.OFFICER] == ["CO_PAY"]
