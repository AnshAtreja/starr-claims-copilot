"""The ruleset's rounding: half-up to its unit, per line (the gold set's convention) or once on
the claim total. Rounding is arithmetic, so its steps cite no clause."""

from decimal import Decimal

from claims_core.policy import inr
from claims_core.rules.state import Working, round_to

RULE_ID = "ROUNDING"


def _unit_text(unit: Decimal) -> str:
    return "whole rupees" if unit == 1 else f"multiples of {inr(unit)}"


def lines(state: Working) -> Working:
    rounding = state.claim.ruleset.rounding
    if rounding.per != "line":
        return state
    for index, result in enumerate(state.lines):
        after = round_to(result.payable, rounding.unit)
        if after != result.payable:
            note = f"rounded to {_unit_text(rounding.unit)}, half-up"
            state = state.line_step(index, RULE_ID, None, note, after)
    return state


def claim(state: Working) -> Working:
    unit = state.claim.ruleset.rounding.unit
    if state.total is None or round_to(state.total, unit) == state.total:
        return state
    note = f"claim total rounded to {_unit_text(unit)}, half-up"
    return state.claim_step(RULE_ID, None, note, round_to(state.total, unit))
