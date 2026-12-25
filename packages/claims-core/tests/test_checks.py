from dataclasses import replace

from claims_core.checks import ProblemCode, check_page
from claims_core.contract import DocType
from claims_core.readings import Method, WrittenLine, reading_from_text

LINES = (("Room rent", "35,000.00"), ("Nursing charges", "4,000.00"), ("Pharmacy", "18,250.00"))


def test_a_printed_total_that_is_not_the_line_sum_is_a_problem() -> None:
    # CLM008: the lines add up to 57,250 but the bill prints 97,250.
    bill = reading_from_text("p1", DocType.BILL, {"printed_total": "97,250.00"}, LINES)
    (problem,) = check_page(bill)
    assert problem.code is ProblemCode.LINES_DIFFER_FROM_TOTAL
    assert "INR 57,250" in problem.detail
    assert "INR 97,250" in problem.detail


def test_room_line_must_be_rate_times_days() -> None:
    fields = {"room_rate": "Rs 7,000", "room_days": "4", "printed_total": "57,250.00"}
    bill = reading_from_text("p1", DocType.BILL, fields, LINES)
    assert [p.code for p in check_page(bill)] == [ProblemCode.ROOM_LINE_DIFFERS]


def test_discharge_before_admission_is_a_problem() -> None:
    fields = {"admission_date": "2026-10-16", "discharge_date": "2026-10-14"}
    summary = reading_from_text("p1", DocType.DISCHARGE_SUMMARY, fields)
    assert [p.code for p in check_page(summary)] == [ProblemCode.DISCHARGE_BEFORE_ADMISSION]


def test_the_total_of_a_bill_in_hindi_must_be_read_alike_by_two_readers() -> None:
    bill = reading_from_text("p1", DocType.BILL, {"printed_total": "57,250.00"}, LINES)
    assert check_page(bill) == ()  # not in Hindi: OCR is the second reader, and weak on handwriting
    hindi = replace(bill, lines=(WrittenLine("कुल 57,250", "Total 57,250"),))
    assert [p.code for p in check_page(hindi)] == [ProblemCode.TOTAL_IN_DOUBT]
    alike = replace(bill.fields["printed_total"], method=Method.MODELS)
    assert check_page(replace(hindi, fields={"printed_total": alike})) == ()
    assert check_page(replace(hindi, fields={})) == ()  # a bill without a total


def test_a_consistent_bill_has_no_problems() -> None:
    fields = {"room_rate": "Rs 7,000", "room_days": "5", "printed_total": "57,250.00"}
    assert check_page(reading_from_text("p1", DocType.BILL, fields, LINES)) == ()
