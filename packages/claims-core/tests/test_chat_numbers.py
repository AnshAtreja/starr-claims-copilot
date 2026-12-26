"""One number however it is written, because a statement and its quote rarely write it alike."""

from decimal import Decimal

import pytest

from claims_core.chat.numbers import numbers


def d(*values: str) -> set[Decimal]:
    return {Decimal(value) for value in values}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("INR 1,08,000.00 a day", d("108000")),
        ("\u20b91,08,000", d("108000")),
        ("1.08 lakh", d("108000")),
        ("2 crore", d("20000000")),
        ("pays 20%, at most 30%", d("20", "30")),
        ("1-0-1 x 5d", d("1", "0", "5")),
        ("Dengue fever (A90)", d("90")),
        ("Dengue fever (ICD-10 code A90)", d("90")),  # "ICD-10" is a name
        ("ICD10 A90, for 10 days", d("90", "10")),
        ("nothing to count here", set()),
    ],
)
def test_amounts_and_plain_numbers(text: str, expected: set[Decimal]) -> None:
    assert numbers(text) == expected


@pytest.mark.parametrize(
    "text", ["2026-11-21", "21/11/2026", "21.11.2026", "21 Nov 2026", "21st November, 2026"]
)
def test_a_date_is_its_day_month_and_year(text: str) -> None:
    assert numbers(text) == d("2026", "11", "21")


def test_a_month_counts_without_a_number_beside_it() -> None:
    assert numbers("admitted in November") == d("11")
    assert numbers("in March 2027") == d("3", "2027")


@pytest.mark.parametrize("text", ["Clause 4.1 may apply", "4.1 may be used"])
def test_the_word_may_is_not_a_month(text: str) -> None:
    assert numbers(text) == d("4.1")


def test_numbers_in_words_count_or_a_sum_could_be_told_in_words() -> None:
    assert numbers("The stay was six days") == d("6")
    assert numbers("sixty days") == d("60")
