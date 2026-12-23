"""The deductions explain the whole difference between billed and payable, to the rupee."""

from decimal import Decimal

from claims_core.adjudication import Adjudication, Step
from claims_core.deductions import Deduction, deductions
from claims_core.engine import adjudicate

BILL = [
    ("Room rent", "108000.00"), ("Nursing charges", "4800.00"), ("Doctor visit charges", "7200.00"),
    ("Pharmacy", "11100.00"), ("Diagnostics", "4800.00"), ("Consumables", "1200.00"),
    ("Admission kit", "1200.00"), ("Cosmetic charges", "400.00"), ("Attendant charges", "600.00"),
]  # fmt: skip


def taken_off(result: Adjudication) -> tuple[Deduction, ...]:
    return deductions([line.steps for line in result.lines], result.steps)


def test_clm003_loses_55533_to_three_rules(make_claim) -> None:
    result = adjudicate(make_claim("smart", BILL, sum_insured="1000000"))
    found = taken_off(result)
    assert found == (
        Deduction("ROOM_RENT_LIMIT", "4.1", Decimal(48000)),
        Deduction("ROOM_RENT_PROPORTIONATE", "4.2", Decimal(5333)),  # 2,133 and 3,200, rounded
        Deduction("NON_PAYABLE_ITEMS", "5.1", Decimal(2200)),
    )
    assert sum(d.amount for d in found) == result.billed - result.payable


def test_rules_on_the_claim_as_a_whole_count_after_those_on_its_lines(make_claim) -> None:
    lines = [("Room rent", "4500.00"), ("Surgeon fees", "45000.00"), ("Toiletries", "600.00")]
    claim = make_claim(
        "senior", lines, sum_insured="300000", room=("Single room", "4500", 1),
        diagnosis="Cataract", icd10="H25.9", procedure="Phacoemulsification with IOL", age=75,
    )  # fmt: skip
    result = adjudicate(claim)
    found = {d.rule_id: d.amount for d in taken_off(result)}
    assert list(found) == sorted(found, key=lambda rule: -found[rule])
    assert {"SUB_LIMIT", "CO_PAY", "NON_PAYABLE_ITEMS"} <= set(found)
    assert sum(found.values()) == result.billed - result.payable


def test_a_rounding_with_no_rule_before_it_stands_for_itself() -> None:
    step = Step("ROUNDING", None, "rounded", Decimal("100.40"), Decimal(100))
    assert deductions([[step]], []) == (Deduction("ROUNDING", None, Decimal("0.40")),)


def test_a_claim_paid_in_full_has_none(make_claim) -> None:
    claim = make_claim("smart", [("Pharmacy", "1000.00")], room=("Ward", "2000", 1))
    assert taken_off(adjudicate(claim)) == ()
