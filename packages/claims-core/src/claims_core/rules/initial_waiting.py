"""Clause 3.1: no illness is payable within 30 days of the first policy start; accidents are."""

from claims_core.adjudication import FindingKind, Question
from claims_core.rules.state import UNKNOWN_START, Working, unsettled
from claims_core.screening import in_initial_wait

RULE_ID = "INITIAL_WAITING_PERIOD"


def apply(state: Working) -> Working:
    claim = state.claim
    rule = claim.ruleset.initial_waiting_period
    if claim.member.first_policy_start is None:
        return state.found(FindingKind.NOTE, RULE_ID, rule.clause, UNKNOWN_START)
    if claim.stay.admission is None:
        text = "the admission date is unknown, so the initial waiting period cannot be checked"
        return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
    if not in_initial_wait(claim.member, claim.stay, claim.ruleset):
        return state
    answer = claim.answers.get(Question.ACCIDENT)
    within = f"admitted within {rule.days} days of the first policy start"
    if answer is not None and answer.applies is True:
        text = f"{within}, for an accident, which clause {rule.clause} exempts"
        return state.found(FindingKind.NOTE, RULE_ID, rule.clause, text)
    if answer is None or answer.applies is None:
        text = unsettled(f"{within}; whether it was an accident is not settled", answer)
        return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
    text = f"Initial waiting period: illness within {rule.days} days of the first policy start"
    return state.found(FindingKind.REJECT, RULE_ID, rule.clause, text)
