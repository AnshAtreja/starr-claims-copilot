from dataclasses import replace

from claims_core.checks import ProblemCode
from claims_core.contract import DocType
from claims_core.merge import AGREED, DOUBTFUL, GROUNDED
from claims_core.readings import Method, PageReading, WrittenLine, reading_from_text
from claims_core.resolve import resolve_claim


def summary(**fields: str) -> PageReading:
    base = {
        "patient_name": "Kiran Bhosale",
        "admission_date": "2026-11-21",
        "discharge_date": "2026-11-27",
        "diagnosis": "Dengue fever (A90)",
    }
    return reading_from_text("summary", DocType.DISCHARGE_SUMMARY, base | fields)


def bill(page_id: str = "bill", total: str = "1,13,000.00", **fields: str) -> PageReading:
    base = {"bill_no": "APO/2026/31199", "patient_name": "Kiran Bhosale", "room_days": "6"}
    items = (("Room rent", "1,08,000.00"), ("Pharmacy", "5,000.00"))
    return reading_from_text(page_id, DocType.BILL, base | {"printed_total": total} | fields, items)


def total_read_by_ocr_too(bill: PageReading) -> PageReading:
    total = replace(bill.fields["printed_total"], method=Method.AGREED, confidence=AGREED)
    return replace(bill, fields={**bill.fields, "printed_total": total})


def test_fields_come_from_the_most_trusted_document_and_say_who_agrees() -> None:
    card = reading_from_text("card", DocType.ID_CARD, {"member_name": "Kiran Bhosale"})
    facts = resolve_claim([summary(), bill(), card])
    name = facts.fields["patient_name"]
    assert (name.value, name.page_id) == ("Kiran Bhosale", "summary")
    assert name.reason == "from the discharge summary; also on the ID card, bill"
    assert facts.value("diagnosis") == "Dengue fever"
    assert facts.value("icd10") == "A90"


def test_a_handwritten_misreading_is_outvoted() -> None:
    script = reading_from_text("rx", DocType.PRESCRIPTION, {"patient_name": "Kishor Bhosale"})
    facts = resolve_claim([script, bill(), summary()])
    assert facts.value("patient_name") == "Kiran Bhosale"
    assert facts.fields["patient_name"].reason.startswith("documents disagree: the value on 2 of 3")


def test_total_billed_is_the_line_sum_even_when_the_printed_total_differs() -> None:
    facts = resolve_claim([summary(), bill(total="1,53,000.00")])  # CLM008's pattern
    assert facts.value("total_billed") == "113000.00"
    assert "printed total differs: INR 1,53,000" in facts.fields["total_billed"].reason
    assert ProblemCode.LINES_DIFFER_FROM_TOTAL in {p.code for p in facts.problems}


def test_lines_that_add_up_to_the_printed_total_confirm_a_doubtful_line() -> None:
    # CLM002's pattern: the model read 7,000 on a line where OCR saw 7,900. Both read the total.
    doubtful = [replace(item, confidence=DOUBTFUL) for item in bill().line_items]
    adds_up = total_read_by_ocr_too(replace(bill(), line_items=tuple(doubtful)))
    total = resolve_claim([adds_up]).fields["total_billed"]
    assert (total.confidence, total.reason) == (
        AGREED, "sum of the lines on the bill; the printed total agrees",
    )  # fmt: skip
    differs = replace(bill(total="1,53,000.00"), line_items=tuple(doubtful))
    differs = total_read_by_ocr_too(differs)
    assert resolve_claim([differs]).fields["total_billed"].confidence == DOUBTFUL


def test_a_total_that_only_a_model_read_confirms_nothing() -> None:
    # On a bad photo of HI-3 a model read 5,480 as 5,300, and the total to match.
    doubtful = [replace(item, confidence=DOUBTFUL) for item in bill().line_items]
    adds_up = replace(bill(), line_items=tuple(doubtful))
    assert resolve_claim([adds_up]).fields["total_billed"].confidence == DOUBTFUL


def test_a_total_in_doubt_is_not_said_to_agree() -> None:
    hindi = replace(bill(), lines=(WrittenLine("कुल 1,13,000", "Total 1,13,000"),))
    assert resolve_claim([hindi]).fields["total_billed"].reason == (
        "sum of the lines on the bill; the printed total could not be read for certain"
    )


def test_a_number_in_doubt_on_one_page_in_hindi_is_not_made_sure_by_another() -> None:
    # On HI-10 both models read a discharge on "11/8" as "17/8", on the bill and on the summary.
    hindi = (WrittenLine("छुट्टी: 17/8/2026", "Discharge: 17/8/2026"),)
    dates = {"admission_date": "2026-08-14", "discharge_date": "2026-08-17"}

    def read(page: PageReading, confidence: float, lines: tuple[WrittenLine, ...]) -> PageReading:
        fields = {n: replace(found, confidence=confidence) for n, found in page.fields.items()}
        return replace(page, fields=fields, lines=lines)

    sure = read(summary(**dates), GROUNDED, hindi)
    facts = resolve_claim([sure, read(bill(**dates), DOUBTFUL, hindi)])
    assert facts.value("discharge_date") == "2026-08-17"
    assert facts.fields["discharge_date"].confidence == DOUBTFUL
    assert facts.fields["patient_name"].confidence == GROUNDED  # a name is compared by its sound
    # A bill in English is another hand, and OCR has read it: it takes nothing away.
    facts = resolve_claim([sure, read(bill(**dates), DOUBTFUL, ())])
    assert facts.fields["discharge_date"].confidence == GROUNDED
    facts = resolve_claim(
        [read(summary(**dates), AGREED, ()), read(bill(**dates), DOUBTFUL, hindi)]
    )
    assert facts.fields["discharge_date"].confidence == AGREED


def test_copies_of_one_bill_count_once() -> None:
    facts = resolve_claim([summary(), bill("scan_01.pdf#1"), bill("scan_02.pdf#1")])
    assert facts.value("total_billed") == "113000.00"
    assert facts.duplicates == {"scan_02.pdf#1": "scan_01.pdf#1"}


def test_discharge_before_admission_is_recovered_from_the_room_days() -> None:
    # CLM016: every document shows admission 16 Oct and discharge 14 Oct; one room day billed.
    dates = {"admission_date": "2026-10-16", "discharge_date": "2026-10-14"}
    facts = resolve_claim([summary(**dates), bill(**dates, room_days="1")])
    discharged = facts.fields["discharge_date"]
    assert discharged.value == "2026-10-17"
    assert "room days on the bill (1)" in discharged.reason
    assert ProblemCode.DISCHARGE_BEFORE_ADMISSION in {p.code for p in facts.problems}


def test_missing_documents_give_missing_fields_not_guesses() -> None:
    facts = resolve_claim([])
    assert facts.value("patient_name") is None
    assert facts.fields["total_billed"].reason == "no bill found"


def test_a_missing_document_is_a_problem_for_an_officer() -> None:
    facts = resolve_claim([summary()])  # no bill: nothing to pay is not the same as Rs 0 payable
    missing = [(p.code, p.page_id, p.detail) for p in facts.problems]
    assert missing == [(ProblemCode.MISSING_FIELD, None, "total_billed is on no document")]
    assert resolve_claim([summary(), bill()]).problems == ()


def test_every_value_names_the_printed_field_it_came_from() -> None:
    """The workbench highlights that field, so it must be one the page really has."""
    card = reading_from_text("card", DocType.ID_CARD, {"member_name": "Kiran Bhosale"})
    broken = {"admission_date": "2026-10-16", "discharge_date": "2026-10-14"}
    pages = {p.page_id: p for p in (summary(**broken), bill(**broken, room_days="1"), card)}
    fields = resolve_claim(list(pages.values())).fields
    for name, found in fields.items():
        if found.value is not None:
            assert found.page_id is not None
            assert found.source in pages[found.page_id].fields, name
        for candidate in found.candidates:
            assert candidate.source in pages[candidate.page_id].fields, name
    assert fields["discharge_date"].source == "room_days"  # what the recovered date rests on
    assert {c.source for c in fields["patient_name"].candidates} == {"patient_name", "member_name"}
