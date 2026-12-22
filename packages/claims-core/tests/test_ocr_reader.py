from collections.abc import Callable
from decimal import Decimal

from claims_core.contract import DocType
from claims_core.ocr import OcrPage
from claims_core.ocr_reader import read_page_with_ocr

type PageBuilder = Callable[..., OcrPage]

BILL = [
    "Apollo Lite Clinic",
    "FINAL BILL / INVOICE",
    "Bill No: APO/2026/31199",
    "Patient: Kiran Bhosale",
    "Age / Sex: 50/M",
    "Policy No: $TH2409318",
    "Admitted: 2026-11-21",
    "Discharged: 2026-11-27",
    "Room: Single room @ Rs 18,000/day x 6",
    "Particulars Amount (Rs)",
    "Room rent 108,000.00",
    "OT charges 12, 000. 00",
    "Ce ae a RRR",
    "Admission kit 1,200.00",
    "TOTAL 121,200.00",
    "Authorised signatory",
]


def test_bill_fields_are_read_by_label(make_page: PageBuilder) -> None:
    reading = read_page_with_ocr(make_page(BILL), DocType.BILL, "p1")
    values = {name: field.value for name, field in reading.fields.items()}
    assert values["hospital"] == "Apollo Lite Clinic"
    assert values["bill_no"] == "APO/2026/31199"
    assert values["patient_name"] == "Kiran Bhosale"
    assert (values["age"], values["sex"]) == ("50", "M")
    assert values["policy_number"] == "STH2409318"  # OCR's $ for S fixed by the code kind
    assert (values["admission_date"], values["discharge_date"]) == ("2026-11-21", "2026-11-27")
    assert (values["room_type"], values["room_rate"], values["room_days"]) == (
        "Single room",
        "18000",
        "6",
    )
    assert values["printed_total"] == "121200.00"


def test_bill_lines_stop_at_the_total_and_join_split_amounts(make_page: PageBuilder) -> None:
    reading = read_page_with_ocr(make_page(BILL), DocType.BILL, "p1")
    lines = [(item.description, item.amount) for item in reading.line_items]
    assert lines == [
        ("Room rent", Decimal("108000.00")),
        ("OT charges", Decimal("12000.00")),
        ("Admission kit", Decimal("1200.00")),
    ]
    assert reading.line_sum() == Decimal("121200.00")


def test_every_value_has_a_box_and_a_confidence(make_page: PageBuilder) -> None:
    reading = read_page_with_ocr(make_page(BILL), DocType.BILL, "p1")
    patient = reading.fields["patient_name"]
    assert patient.box is not None
    assert patient.box.y0 == 100 + 3 * 60  # the fourth row
    assert patient.confidence == 0.9


def test_value_stops_at_the_next_label_on_the_same_row(make_page: PageBuilder) -> None:
    page = make_page(["Precision Diagnostics Lab", "Patient: Kiran Bhosale Collected: 2026-11-21"])
    reading = read_page_with_ocr(page, DocType.LAB_REPORT, "p1")
    assert reading.value("patient_name") == "Kiran Bhosale"
    assert reading.value("collected_date") == "2026-11-21"


def test_label_with_colon_beats_the_same_word_in_a_line_item(make_page: PageBuilder) -> None:
    page = make_page(["Room rent 30,000.00", "Room: ICU @ Rs 5,400/day x 2"])
    reading = read_page_with_ocr(page, DocType.BILL, "p1")
    assert reading.value("room_type") == "ICU"
    assert reading.value("room_rate") == "5400"


def test_missing_fields_are_absent_not_guessed(make_page: PageBuilder) -> None:
    reading = read_page_with_ocr(make_page(["STARR HEALTH INSURANCE"]), DocType.ID_CARD, "p1")
    assert "member_name" not in reading.fields
