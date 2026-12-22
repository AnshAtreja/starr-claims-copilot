"""Clause 5.1: listed items (admission kit, gloves, attendant charges, ...) pay nothing."""

from decimal import Decimal

from claims_core.adjudication import FindingKind
from claims_core.categories import LineCategory
from claims_core.rules.state import Working

RULE_ID = "NON_PAYABLE_ITEMS"


def apply(state: Working) -> Working:
    rule = state.claim.ruleset.non_payable
    listed = {item.casefold() for item in rule.items}
    for index, result in enumerate(state.lines):
        line = result.line
        if line.category is not LineCategory.NON_PAYABLE:
            continue
        if (line.item or "").casefold() not in listed:
            text = f"{line.item!r} is not a clause {rule.clause} item under this ruleset"
            state = state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
            continue
        note = f"{line.item} is not payable"
        state = state.line_step(index, RULE_ID, rule.clause, note, Decimal(0))
    return state
