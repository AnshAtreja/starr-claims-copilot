"""A quote counts only when it is really in its source, and does not turn its meaning round."""

from collections.abc import Callable

import pytest

from claims_core.chat.quotes import Standing, find
from claims_core.chat.sources import Page, Passage, PassageKind
from claims_core.contract import DocType
from claims_core.ocr import OcrPage

type PageBuilder = Callable[..., OcrPage]

SUMMARY = [
    "Apollo Lite Clinic",
    "DISCHARGE SUMMARY",
    "IP No: IP-31199",
    "Diagnosis: Dengue fever (A90)",
    "History: No history of diabetes or",
    "hypertension. Fever for 4 days.",
    "Course: treated with IV fluids and paracetamol",
]
BILL = ["Room rent 108,000.00", "Diagnostics 4,800.90", "TOTAL 112,800.00"]  # 4,800.00 misread
HANDWRITTEN = ["Dr. P. Sinha", "Rx Tab Lbuproten 40 0 SOS", "Rx Tab Pantaprazee 4 9 1-0-0 * 7d"]


@pytest.fixture
def summary(make_page: PageBuilder) -> Page:
    return Page("P1", "summary.pdf#1", DocType.DISCHARGE_SUMMARY, make_page(SUMMARY))


@pytest.fixture
def bill(make_page: PageBuilder) -> Page:
    return Page("P2", "bill.pdf#1", DocType.BILL, make_page(BILL))


@pytest.fixture
def prescription(make_page: PageBuilder) -> Page:
    """A page that OCR cannot read well: one of the pack, with the medicine it missed."""
    page = make_page(HANDWRITTEN, confidence=0.68)
    return Page("P3", "rx.jpg#1", DocType.PRESCRIPTION, page)


CLAUSE = Passage(
    "5.1", PassageKind.CLAUSE,
    "Non-payable items. The following are not payable: admission kit, toiletries, gloves.",
)  # fmt: skip


def test_words_that_both_readers_saw_are_proven_with_their_place(summary: Page) -> None:
    quote = find(summary, "Diagnosis: Dengue fever (A90)")
    assert quote is not None
    assert quote.standing is Standing.PROVEN
    row = summary.ocr.rows[3]
    assert quote.box == row.box


def test_a_quote_may_run_over_two_rows(summary: Page) -> None:
    quote = find(summary, "No history of diabetes or hypertension")
    assert quote is not None
    assert quote.standing is Standing.PROVEN


@pytest.mark.parametrize(
    "words",
    [
        "Diagnosis: Viral fever (A90)",  # one wrong word in a quote that is right otherwise
        "Known diabetic since 2015",
        "ed",  # on every page, so it says nothing
        "...",
    ],
)
def test_words_that_are_not_on_a_page_ocr_reads_well_fail(summary: Page, words: str) -> None:
    assert find(summary, words) is None


@pytest.mark.parametrize(
    "words",
    [
        "history of diabetes",  # leaves the "No" out
        "hypertension. Fever for 4 days",  # and here it is on the row above
        "No Diagnosis: Dengue fever (A90)",  # adds one
        "Course: treated without IV fluids and paracetamol",
    ],
)
def test_a_quote_that_turns_the_meaning_round_fails(summary: Page, words: str) -> None:
    assert find(summary, words) is None


def test_the_no_of_a_number_is_not_a_negation(summary: Page) -> None:
    assert find(summary, "IP-31199") is not None
    assert find(summary, "IP No: IP-31199") is not None


def test_a_digit_that_ocr_read_differently_is_for_the_officer_to_compare(bill: Page) -> None:
    right, misread = find(bill, "Room rent 108,000.00"), find(bill, "Diagnostics 4,800.00")
    assert right is not None
    assert right.standing is Standing.PROVEN
    assert misread is not None
    assert misread.standing is Standing.COMPARE
    assert misread.box is not None  # the officer is still led to the place


def test_an_invented_amount_fails(bill: Page) -> None:
    assert find(bill, "Diagnostics 97,250.00") is None


def test_ocr_may_split_words_and_misread_letters(prescription: Page) -> None:
    quote = find(prescription, "Tab Ibuprofen 400 SOS")
    assert quote is not None
    assert quote.standing is Standing.PROVEN


def test_what_ocr_cannot_read_is_for_the_officer_to_compare(prescription: Page) -> None:
    missed = find(prescription, "Cap Amoxiclav 625 1-0-1 x 5d")
    assert missed is not None
    assert (missed.standing, missed.box) == (Standing.COMPARE, None)


def test_a_clause_is_quoted_word_for_word() -> None:
    quote = find(CLAUSE, "the following are NOT payable:  admission kit")
    assert quote is not None
    assert quote.words == "The following are not payable: admission kit"  # the policy's own text
    assert find(CLAUSE, "The following are not payable: toiletries") is None  # skips a word
    assert find(CLAUSE, "The following are not payable: admision kit") is None  # we wrote it


def test_a_piece_of_a_clause_that_says_the_opposite_fails() -> None:
    assert find(CLAUSE, "admission kit, toiletries") is None
    assert find(CLAUSE, "payable items") is None  # of "Non-payable items"
