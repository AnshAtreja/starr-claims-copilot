"""Clause 5.2: cosmetic treatment, self-inflicted injury and treatment outside India."""

from claims_core.adjudication import FindingKind, Question
from claims_core.rules.state import Working, unsettled

RULE_ID = "EXCLUSIONS"


def apply(state: Working) -> Working:
    rule = state.claim.ruleset.exclusions
    answer = state.claim.answers.get(Question.EXCLUSION)
    if answer is None or answer.applies is False:
        return state
    if answer.applies is None:
        possible = f" as {answer.item}" if answer.item else ""
        text = unsettled(f"the treatment may be excluded{possible}; not settled", answer)
        return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
    return state.found(FindingKind.REJECT, RULE_ID, rule.clause, f"Excluded: {answer.item}")
