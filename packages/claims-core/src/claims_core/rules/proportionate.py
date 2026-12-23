"""Clause 4.2: above the room limit, room-linked charges are paid in the same proportion.

Nursing, doctor visits, surgeon, anaesthetist and OT scale by limit / rate charged; pharmacy,
implants, consumables and diagnostics are not reduced. Amounts keep full precision here; the
ruleset's rounding step comes after.
"""

from claims_core.policy import inr
from claims_core.rules.state import Working

RULE_ID = "ROOM_RENT_PROPORTIONATE"


def apply(state: Working) -> Working:
    if state.room is None:
        return state
    rule = state.claim.ruleset.proportionate_deduction
    limit, rate = state.room.limit, state.room.rate
    for index, result in enumerate(state.lines):
        category = result.line.category
        if category is None:
            continue
        if category in rule.scaled:
            note = f"{rule.scaled[category]} paid in the proportion {inr(limit)} / {inr(rate)}"
            after = result.payable * limit / rate  # multiply first: exact when it terminates
            state = state.line_step(index, RULE_ID, rule.clause, note, after)
        elif category in rule.not_scaled:
            note = f"{rule.not_scaled[category]}: not reduced with the room rent"
            state = state.line_step(index, RULE_ID, rule.clause, note, result.payable)
    return state
