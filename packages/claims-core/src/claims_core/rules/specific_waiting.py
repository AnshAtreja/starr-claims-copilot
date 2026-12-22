"""Clause 3.2: listed conditions are payable only after 24 months of continuous cover."""

from claims_core.adjudication import FindingKind, Question
from claims_core.rules.state import UNKNOWN_START, Working, unsettled
from claims_core.screening import in_specific_wait

RULE_ID = "SPECIFIC_WAITING_PERIOD"


def apply(state: Working) -> Working:
    claim = state.claim
    rule = claim.ruleset.specific_waiting_period
    if claim.member.first_policy_start is None:
        return state.found(FindingKind.NOTE, RULE_ID, rule.clause, UNKNOWN_START)
    if claim.stay.admission is None:
        text = "the admission date is unknown, so the specific waiting period cannot be checked"
        return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
    if not in_specific_wait(claim.member, claim.stay, claim.ruleset):
        return state
    answer = claim.answers.get(Question.LISTED_CONDITION)
    if answer is None or answer.applies is None:
        text = unsettled(
            f"admitted within {rule.months} months of the first policy start; whether the "
            "treatment is a listed condition is not settled",
            answer,
        )
        return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
    if not answer.applies:
        return state
    text = f"Specific waiting period: {answer.item} within {rule.months} months of cover"
    return state.found(FindingKind.REJECT, RULE_ID, rule.clause, text)
