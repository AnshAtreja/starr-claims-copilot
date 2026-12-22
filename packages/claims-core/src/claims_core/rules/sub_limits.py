"""Clause 4.3: cataract surgery is paid up to a fixed amount per eye, after other deductions."""

from claims_core.adjudication import Question
from claims_core.policy import SubLimit, inr
from claims_core.rules.state import Working

RULE_ID = "SUB_LIMIT"


def apply(state: Working) -> Working:
    for limit in state.claim.ruleset.sub_limits:
        total = state.total
        if total is None or not _treats(state, limit):
            continue
        count = state.claim.terms.eyes(*state.claim.treatment.texts()) if limit.per == "eye" else 1
        cap = limit.amount * count
        label = f"{limit.condition.capitalize()} sub-limit {inr(limit.amount)}"
        label += f" per eye x {count}" if count > 1 else ""
        if total > cap:
            state = state.claim_step(RULE_ID, limit.clause, label, cap)
        else:
            note = f"{label}: the total is within it"
            state = state.claim_step(RULE_ID, limit.clause, note, total)
    return state


def _treats(state: Working, limit: SubLimit) -> bool:
    claim = state.claim
    terms = claim.terms.conditions.get(limit.condition)
    if terms is not None and terms.found_in(claim.treatment.texts(), claim.treatment.icd10):
        return True
    answer = claim.answers.get(Question.LISTED_CONDITION)
    return bool(answer and answer.applies and answer.item == limit.condition)
