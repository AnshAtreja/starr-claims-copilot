"""Clause 1.3: nothing above the sum insured is payable. The remaining balance for the policy
year is not available from the core, so the cap is the full sum insured (discovery question 8)."""

from claims_core.adjudication import FindingKind
from claims_core.policy import inr
from claims_core.rules.state import Working

RULE_ID = "SUM_INSURED_CAP"


def apply(state: Working) -> Working:
    clause = state.claim.ruleset.sum_insured.clause
    sum_insured = state.claim.member.sum_insured
    if sum_insured is None:
        text = "the sum insured is unknown, so the payable is not capped"
        return state.found(FindingKind.NOTE, RULE_ID, clause, text)
    if state.total is not None and state.total > sum_insured:
        return state.claim_step(RULE_ID, clause, f"capped at the sum insured {inr(sum_insured)}",
                                sum_insured)  # fmt: skip
    return state
