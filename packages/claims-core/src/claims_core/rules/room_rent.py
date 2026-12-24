"""Clause 4.1: room rent is paid up to a daily limit, one for a normal room and one for ICU."""

from dataclasses import replace
from decimal import Decimal

from claims_core.adjudication import FindingKind, Stay
from claims_core.categories import LineCategory
from claims_core.policy import days_text, inr
from claims_core.rules.state import RoomPrice, Working

RULE_ID = "ROOM_RENT_LIMIT"


def apply(state: Working) -> Working:
    claim = state.claim
    rule = claim.ruleset.room_rent
    rooms = [i for i, r in enumerate(state.lines) if r.line.category is LineCategory.ROOM_RENT]
    if not rooms:
        return state
    if state.day_care is not None:  # CR-001: no room stay to limit, so 4.2 scales nothing either
        note = "no room rent limit on a day-care claim"
        for i in rooms:
            state = state.line_step(i, RULE_ID, state.day_care.clause, note, state.lines[i].payable)
        return state
    if len(rooms) > 1:
        text = "more than one room rent line, so the daily rates cannot be told apart"
        return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
    index, result = rooms[0], state.lines[rooms[0]]
    icu = claim.terms.is_icu(claim.stay.room_type, result.line.line.description)
    limit_rule = rule.icu if icu else rule.normal
    limit = limit_rule.daily(claim.member.sum_insured)
    if limit is None:
        text = "the sum insured is unknown, so the room rent limit cannot be set"
        return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
    days, rate = days_and_rate(claim.stay, result.billed)
    if days is None or rate is None:
        text = "the room's daily rate or number of days is unknown"
        return state.found(FindingKind.OFFICER, RULE_ID, rule.clause, text)
    room = "ICU" if icu else "normal room"
    basis = limit_rule.basis(claim.member.sum_insured)
    limit_text = f"the {room} limit of {inr(limit)} a day ({basis})"
    if rate <= limit:
        note = f"{inr(rate)} a day is within {limit_text}"
        return state.line_step(index, RULE_ID, rule.clause, note, result.payable)
    note = f"{inr(rate)} a day is above {limit_text}: pays {inr(limit)} x {days_text(days)}"
    capped = state.line_step(index, RULE_ID, rule.clause, note, min(result.payable, limit * days))
    return replace(capped, room=RoomPrice(limit, rate))


def days_and_rate(stay: Stay, billed: Decimal) -> tuple[int | None, Decimal | None]:
    """Days from the bill, else the dates; the rate from the bill, else the line / days."""
    days = stay.room_days
    if days is None and stay.admission and stay.discharge and stay.discharge > stay.admission:
        days = (stay.discharge - stay.admission).days
    rate = stay.room_rate
    if rate is None and days:
        rate = billed / days
    if days is None and rate and billed % rate == 0:
        days = int(billed / rate)
    return days, rate
