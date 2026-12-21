from collections.abc import Callable

from claims_core.contract import DocType
from claims_core.merge import AGREED, DOUBTFUL, merge_readings
from claims_core.ocr import OcrPage
from claims_core.ocr_reader import read_page_with_ocr
from claims_core.readings import Method, reading_from_text

type PageBuilder = Callable[..., OcrPage]

ROWS = [
    "Apollo Lite Clinic",
    "Patient: Venkat Pillai",
    "Admitted: 2026-11-21",
    "Particulars Amount (Rs)",
    "Room rent 108,000.00",
    "Diagnostics 4,800.90",  # OCR misread of 4,800.00
    "TOTAL 112,800.00",
]


def test_readers_that_agree_give_a_trusted_value_with_the_ocr_box(make_page: PageBuilder) -> None:
    page = make_page(ROWS)
    model = reading_from_text("p1", DocType.BILL, {"patient_name": "Venkat Pillai"})
    merged = merge_readings(model, read_page_with_ocr(page, DocType.BILL, "p1"), page)
    patient = merged.fields["patient_name"]
    assert (patient.method, patient.confidence) == (Method.AGREED, AGREED)
    assert patient.box is not None


def test_disagreement_keeps_the_model_value_and_records_the_ocr_one(make_page: PageBuilder) -> None:
    page = make_page(ROWS)
    model = reading_from_text("p1", DocType.BILL, {"admission_date": "2026-11-22"})
    merged = merge_readings(model, read_page_with_ocr(page, DocType.BILL, "p1"), page)
    admitted = merged.fields["admission_date"]
    assert (admitted.value, admitted.confidence) == ("2026-11-22", DOUBTFUL)
    assert admitted.alternative == "2026-11-21"


def test_a_field_only_ocr_found_is_kept_at_lower_confidence(make_page: PageBuilder) -> None:
    page = make_page(ROWS)
    model = reading_from_text("p1", DocType.BILL, {})
    merged = merge_readings(model, read_page_with_ocr(page, DocType.BILL, "p1"), page)
    assert merged.fields["patient_name"].method is Method.OCR
    assert merged.fields["patient_name"].confidence < 0.9


def test_line_amounts_are_compared_line_by_line(make_page: PageBuilder) -> None:
    page = make_page(ROWS)
    items = (("Room rent", "1,08,000.00"), ("Diagnostics", "4,800.00"))
    model = reading_from_text("p1", DocType.BILL, {"printed_total": "1,12,800.00"}, items)
    merged = merge_readings(model, read_page_with_ocr(page, DocType.BILL, "p1"), page)
    room, diagnostics = merged.line_items
    assert room.method is Method.AGREED
    assert (diagnostics.method, diagnostics.alternative) == (Method.LLM, "4,800.90")
    assert merged.line_sum() == 112800  # the model's reading adds up to the printed total
