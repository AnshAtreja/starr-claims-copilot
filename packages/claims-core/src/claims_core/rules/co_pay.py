"""Clause 6.1: the member's share, after all other deductions and sub-limits."""

from dataclasses import replace

from claims_core.adjudication import FindingKind
from claims_core.policy import percent_text
from claims_core.rules.state import CoPaid, Working, round_to

RULE_ID = "CO_PAY"


def apply(state: Working) -> Working:
    claim = state.claim
    rule = claim.ruleset.co_pay
    if rule.percent == 0 or state.total is None:
        return state
    percent = percent_text(rule.percent)
    if rule.from_age is not None:
        age = claim.member.age_at_admission
        if age is None:
            text = f"age at admission unknown, so whether the {percent} co-pay applies is open"
            return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
        if age < rule.from_age:
            note = f"No co-pay: under {rule.from_age} at admission"
            return state.claim_step(RULE_ID, rule.clause, note, state.total)
    after = round_to(state.total * (100 - rule.percent) / 100, claim.ruleset.rounding.unit)
    paid = state.claim_step(RULE_ID, rule.clause, f"Co-pay {percent}", after)
    return replace(paid, co_paid=CoPaid(state.total, rule.percent))
