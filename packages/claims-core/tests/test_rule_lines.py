"""Line rules: categories, 5.1 non-payables, the 4.1 room limit, 4.2 proportion, rounding."""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal

from claims_core.adjudication import FindingKind
from claims_core.rules import line_categories, non_payable, proportionate, room_rent, rounding
from claims_core.rules.state import Working

ROOM_ABOVE = [("Room rent", "108000"), ("Nursing charges", "4800"), ("Pharmacy", "11100")]


def run(state: Working, *rules: Callable[[Working], Working]) -> Working:
    for rule in rules:
        state = rule(state)
    return state


def payable(state: Working) -> dict[str, Decimal]:
    return {r.line.line.description: r.payable for r in state.lines}


def test_unplaced_or_unreadable_lines_go_to_an_officer(make_claim) -> None:
    claim = make_claim(lines=[("Mystery charge", "500"), ("Pharmacy", None)])
    state = line_categories.apply(Working.start(claim))
    assert [f.kind for f in state.findings] == [FindingKind.OFFICER, FindingKind.OFFICER]
    assert payable(state)["Mystery charge"] == Decimal(500)  # paid as billed until decided


def test_non_payable_items_pay_nothing_citing_clause_5_1(make_claim) -> None:
    claim = make_claim(lines=[("Gloves", "250"), ("Diet charges for attendant", "400")])
    state = non_payable.apply(Working.start(claim))
    assert set(payable(state).values()) == {Decimal(0)}
    assert {s.clause_id for r in state.lines for s in r.steps} == {"5.1"}


def test_an_item_the_plan_no_longer_lists_is_not_zeroed(make_claim) -> None:
    claim = make_claim(lines=[("Gloves", "250")])
    items = tuple(i for i in claim.ruleset.non_payable.items if i != "gloves")
    listed = claim.ruleset.non_payable.model_copy(update={"items": items})
    ruleset = claim.ruleset.model_copy(update={"non_payable": listed})
    state = non_payable.apply(Working.start(replace(claim, ruleset=ruleset)))
    assert payable(state)["Gloves"] == Decimal(250)
    assert [f.kind for f in state.findings] == [FindingKind.OFFICER]


def test_a_room_within_the_limit_is_paid_and_scales_nothing(make_claim) -> None:
    claim = make_claim(lines=ROOM_ABOVE[:1], sum_insured="2000000")  # 1% = Rs 20,000 a day
    state = room_rent.apply(Working.start(claim))
    assert payable(state)["Room rent"] == Decimal(108000)
    assert state.room is None
    assert "within" in state.lines[0].steps[0].note


def test_above_the_limit_room_is_capped_and_linked_charges_scale(make_claim) -> None:
    state = run(Working.start(make_claim(lines=ROOM_ABOVE)), room_rent.apply, proportionate.apply)
    assert payable(state)["Room rent"] == Decimal(60000)  # Rs 10,000 x 6
    assert payable(state)["Nursing charges"] == Decimal(4800) * 10000 / 18000
    assert payable(state)["Pharmacy"] == Decimal(11100)  # 4.2: not reduced
    assert [s.clause_id for s in state.lines[2].steps] == ["4.2"]  # says so, changes nothing


def test_icu_takes_the_icu_limit(make_claim) -> None:
    claim = make_claim(lines=[("Room rent", "28000")], room=("ICU", "14000", 2))
    state = room_rent.apply(Working.start(claim))  # 2% of Rs 10,00,000 = Rs 20,000 a day
    assert payable(state)["Room rent"] == Decimal(28000)
    assert state.room is None


def test_a_percentage_limit_needs_the_sum_insured(make_claim) -> None:
    claim = make_claim(lines=ROOM_ABOVE[:1], sum_insured=None)
    state = room_rent.apply(Working.start(claim))
    assert [f.kind for f in state.findings] == [FindingKind.OFFICER]


def test_room_days_come_from_the_dates_when_the_bill_omits_them(make_claim) -> None:
    claim = make_claim(lines=[("Room rent", "36000")], room=("Single room", "6000", None),
                       plan="family", sum_insured="500000")  # fmt: skip
    state = room_rent.apply(Working.start(claim))  # 21 -> 27 Nov: 6 days at the Rs 6,000 limit
    assert payable(state)["Room rent"] == Decimal(36000)


def test_two_room_lines_go_to_an_officer(make_claim) -> None:
    claim = make_claim(lines=[("Room rent", "10000"), ("Room charges", "5000")])
    assert [f.kind for f in room_rent.apply(Working.start(claim)).findings] == [FindingKind.OFFICER]


def test_each_line_is_rounded_half_up_to_whole_rupees(make_claim) -> None:
    state = run(Working.start(make_claim(lines=ROOM_ABOVE)),
                room_rent.apply, proportionate.apply, rounding.lines)  # fmt: skip
    assert payable(state)["Nursing charges"] == Decimal(2667)
    assert state.lines[1].steps[-1].rule_id == rounding.RULE_ID
    assert state.lines[1].steps[-1].clause_id is None  # arithmetic, not a clause
