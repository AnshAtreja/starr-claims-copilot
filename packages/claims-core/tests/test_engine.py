"""The insurer's worked examples, end to end through every rule (AGENTS.md section 7)."""

from datetime import date
from decimal import Decimal

from claims_core.adjudication import FindingKind
from claims_core.engine import adjudicate

CLM003 = [
    ("Room rent", "108000.00"), ("Nursing charges", "4800.00"), ("Doctor visit charges", "7200.00"),
    ("Pharmacy", "11100.00"), ("Diagnostics", "4800.00"), ("Consumables", "1200.00"),
    ("Admission kit", "1200.00"), ("Cosmetic charges", "400.00"), ("Attendant charges", "600.00"),
]  # fmt: skip


def test_clm003_pays_83767_with_a_step_trail_on_every_line(make_claim) -> None:
    result = adjudicate(make_claim("smart", CLM003, sum_insured="1000000"))
    assert result.billed == Decimal("139300.00")
    assert result.payable == Decimal("83767")
    payable = {line.line.line.description: line.payable for line in result.lines}
    assert payable["Room rent"] == Decimal("60000")  # 4.1: Rs 10,000 x 6, not Rs 18,000 x 6
    assert payable["Nursing charges"] == Decimal("2667")  # 4.2: 4,800 x 10,000 / 18,000, rounded
    assert payable["Pharmacy"] == Decimal("11100.00")  # 4.2: not reduced
    assert payable["Admission kit"] == 0  # 5.1
    nursing = next(line for line in result.lines if line.line.line.description == "Nursing charges")
    assert [s.rule_id for s in nursing.steps] == ["ROOM_RENT_PROPORTIONATE", "ROUNDING"]
    assert nursing.steps[0].after == Decimal(4800) * 10000 / 18000
    assert result.clauses_applied() == ("4.1", "4.2", "5.1")
    assert all(line.line.citation for line in result.lines)  # every line cites its clause


def test_clm010_rounds_each_line_to_whole_rupees_like_the_gold_set(make_claim) -> None:
    lines = [
        ("Room rent", "43200.00"), ("Nursing charges", "3200.00"),
        ("Doctor visit charges", "4800.00"), ("Pharmacy", "7000.00"), ("Diagnostics", "4600.00"),
        ("Consumables", "4100.00"), ("Diet charges for attendant", "400.00"),
        ("Toiletries", "400.00"), ("Telephone charges", "400.00"),
    ]  # fmt: skip
    claim = make_claim("family", lines, sum_insured="300000", room=("Single room", "10800", 4))
    assert adjudicate(claim).payable == Decimal("44145")  # rounding once on the total gives 44,144


def test_clm013_cataract_sub_limit_then_senior_co_pay_pays_24000(make_claim) -> None:
    lines = [
        ("Room rent", "4500.00"), ("Nursing charges", "800.00"),
        ("Doctor visit charges", "1200.00"), ("Surgeon fees", "25000.00"),
        ("Anaesthetist fees", "9000.00"), ("OT charges", "12000.00"), ("Implants", "15000.00"),
        ("Pharmacy", "5700.00"), ("Diagnostics", "7700.00"), ("Consumables", "3000.00"),
        ("Diet charges for attendant", "600.00"),
    ]  # fmt: skip
    claim = make_claim(
        "senior", lines, sum_insured="300000", room=("Single room", "4500", 1),
        diagnosis="Cataract", icd10="H25.9", procedure="Phacoemulsification with IOL", age=75,
    )  # fmt: skip
    result = adjudicate(claim)
    assert [(s.rule_id, s.after) for s in result.steps] == [
        ("LINE_TOTAL", Decimal("83900.00")),
        ("SUB_LIMIT", Decimal("30000")),  # 4.3 after the other deductions
        ("CO_PAY", Decimal("24000")),  # 6.1 last: 20% of the sub-limited amount
    ]
    assert result.payable == Decimal("24000")


def test_the_same_input_always_gives_the_same_adjudication(make_claim) -> None:
    claim = make_claim("smart", CLM003)
    assert adjudicate(claim) == adjudicate(claim)


def test_without_the_core_the_waiting_periods_are_noted_as_not_verified(make_claim) -> None:
    result = adjudicate(make_claim("smart", CLM003, admission=date(2026, 11, 21)))
    notes = [f for f in result.findings if f.kind is FindingKind.NOTE]
    assert {f.clause_id for f in notes} == {"3.1", "3.2"}
