"""CR-001: a claim is a day-care claim when its discharge summary says so, or when the patient was
discharged on the date of admission. Every other claim is an inpatient claim.

The request names these two signs and six treatments. The signs decide: a claim with a sign and none
of the treatments is a day-care claim too, and the officer is told.
"""

from dataclasses import replace

from claims_core.adjudication import ClaimInput, FindingKind
from claims_core.rules.state import Working

RULE_ID = "CLAIM_TYPE"


def apply(state: Working) -> Working:
    claim = state.claim
    rule = claim.ruleset.day_care
    if rule is None:
        return state
    sign = _sign(claim)
    if sign is None:
        return state.found(FindingKind.CLAIM_TYPE, RULE_ID, None, "Inpatient claim")
    state = replace(state, day_care=rule)
    state = state.found(FindingKind.CLAIM_TYPE, RULE_ID, rule.clause, f"Day-care claim: {sign}")
    if any(terms.found_in(claim.treatment.texts()) for terms in rule.treatments.values()):
        return state
    text = f"the papers name none of the day-care treatments: {', '.join(rule.treatments)}"
    return state.found(FindingKind.NOTE, RULE_ID, rule.clause, text)


def _sign(claim: ClaimInput) -> str | None:
    if claim.says_day_care:
        return "the discharge summary says so"
    stay = claim.stay
    if stay.admission is not None and stay.admission == stay.discharge:
        return "admitted and discharged on the same date"
    return None
