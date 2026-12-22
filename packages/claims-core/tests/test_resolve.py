from claims_core.checks import ProblemCode
from claims_core.contract import DocType
from claims_core.readings import PageReading, reading_from_text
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


def test_fields_come_from_the_most_trusted_document_and_say_who_agrees() -> None:
    card = reading_from_text("card", DocType.ID_CARD, {"member_name": "Kiran Bhosale"})
    facts = resolve_claim([summary(), bill(), card])
    name = facts.fields["patient_name"]
    assert (name.value, name.page_id) == ("Kiran Bhosale", "summary")
    assert name.reason == "from the discharge summary; ID card, bill agree"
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
    assert "printed total differs" in facts.fields["total_billed"].reason
    assert ProblemCode.LINES_DIFFER_FROM_TOTAL in {p.code for p in facts.problems}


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
    assert "room day(s)" in discharged.reason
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
