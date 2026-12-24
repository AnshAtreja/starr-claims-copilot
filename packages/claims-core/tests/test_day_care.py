"""The words "day care" on a discharge summary, and the fact they become (CR-001)."""

import pytest

from claims_core.contract import DocType
from claims_core.day_care import FIELD, with_day_care
from claims_core.inputs import says_day_care
from claims_core.ocr import OcrPage
from claims_core.ocr_reader import read_page_with_ocr
from claims_core.readings import Method, PageReading, reading_from_text
from claims_core.resolve import resolve_claim

HEAD = ["City Care Hospital", "DISCHARGE SUMMARY", "Name: Ravi Kumar"]


def read(page: OcrPage, doc_type: DocType = DocType.DISCHARGE_SUMMARY) -> PageReading:
    return with_day_care(read_page_with_ocr(page, doc_type, "ds.pdf#1"), page)


@pytest.mark.parametrize(
    ("row", "said"),
    [
        ("Type of admission: Day care", "Day care"),
        ("Procedure: Tonsillectomy (day-care)", "day-care"),
        ("DAY CARE PROCEDURE", "DAY CARE"),
        ("Admitted for day - care surgery.", "day - care"),
        ("Planned as daycare treatment", "daycare"),
        ("Day\u2013care patient", "Day\u2013care"),
    ],
)
def test_the_words_are_found_however_they_are_written(make_page, row: str, said: str) -> None:
    found = read(make_page([*HEAD, row])).fields[FIELD]
    assert (found.value, found.method) == (said, Method.OCR)


@pytest.mark.parametrize(
    "row",
    [
        "Course in hospital: recovery uneventful",
        "Review after 1 day. Care of the wound explained.",
        "Kept for 2 days, careful mobilisation",
        "Lotus Eye Care Centre",
        "Seen every Sunday, carers informed",
    ],
)
def test_other_words_are_not_taken_for_them(make_page, row: str) -> None:
    assert FIELD not in read(make_page([*HEAD, row])).fields


def test_the_place_on_the_page_is_that_of_the_two_words(make_page) -> None:
    page = make_page([*HEAD, "Admitted as a day care patient"])
    day, care = (word.box for word in page.rows[-1].words[3:5])
    assert read(page).fields[FIELD].box == day.union(care)


def test_the_words_are_found_across_a_line_break(make_page) -> None:
    assert FIELD in read(make_page([*HEAD, "Lithotripsy done as a day", "care procedure."])).fields


def test_only_the_discharge_summary_counts(make_page) -> None:
    page = make_page([*HEAD, "Room: Day care bed"])
    assert FIELD not in read(page, DocType.BILL).fields


def test_what_the_model_copied_helps_when_ocr_could_not_read_the_page(make_page) -> None:
    copied = {"procedure": "Phacoemulsification with IOL (day care)"}
    reading = reading_from_text("ds.jpg#1", DocType.DISCHARGE_SUMMARY, copied)
    found = with_day_care(reading, make_page(["smudge"])).fields[FIELD]
    assert (found.value, found.method) == ("day care", Method.LLM)


def test_looking_twice_changes_nothing(make_page) -> None:
    page = make_page([*HEAD, "Day care"])
    assert with_day_care(read(page), page) == read(page)


def test_the_claim_has_the_fact_only_when_a_summary_says_so(make_page) -> None:
    said = resolve_claim([read(make_page([*HEAD, "Day care"]))])
    assert says_day_care(said)
    assert said.fields[FIELD].reason == "from the discharge summary"
    unsaid = resolve_claim([read(make_page(HEAD))])
    assert not says_day_care(unsaid)
    assert FIELD not in unsaid.fields  # so nobody reads that something is missing
