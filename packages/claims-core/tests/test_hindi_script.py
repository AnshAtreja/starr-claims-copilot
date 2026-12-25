"""What code reads in Hindi by itself: digits, dates, a sex, and two spellings of one word."""

import pytest

from claims_core.fields import Kind, canonical
from claims_core.hindi.script import alike, fold, is_hindi, numbers, plain


@pytest.mark.parametrize("text", ["दवाइयाँ", "Bill बिल", "डॉ. Verma", "58 वर्ष"])
def test_a_word_in_hindi_letters_makes_a_text_hindi(text: str) -> None:
    assert is_hindi(text)


@pytest.mark.parametrize("text", ["Medicines", "रु. 5,000", "५८,०००", "१२/११/२०२६", "₹ 500/-", ""])
def test_digits_and_the_word_for_rupees_do_not(text: str) -> None:
    """English bills print "रु." too, and a number says the same in both digits."""
    assert not is_hindi(text)


@pytest.mark.parametrize(
    ("one", "other"),
    [("नवम्बर", "नवंबर"), ("दवाई", "दवाइ"), ("फ़ीस", "फीस"), ("मोतियाबिन्द", "मोतियाबिंद"),
     ("आँख", "आंख")],
)  # fmt: skip
def test_two_ways_to_write_a_word_are_one(one: str, other: str) -> None:
    assert fold(one) == fold(other)


def test_a_slip_of_a_letter_leaves_two_texts_alike_and_another_word_does_not() -> None:
    assert alike("ऑपरेशन थिएटर शुल्क", "ऑपरेशन थियेटर शुल्क")
    assert not alike("दवाइयाँ", "दस्ताने")


def test_the_numbers_in_a_text_are_the_same_in_both_digits() -> None:
    assert numbers("३ दिन x 2,000") == numbers("3 days x २,०००") == {"3", "2", "000"}


@pytest.mark.parametrize(
    ("text", "iso"),
    [
        ("12 नवंबर 2026", "2026-11-12"),
        ("१२ नवम्बर, २०२६", "2026-11-12"),
        ("12/11/26", "2026-11-12"),
        ("दिनांक १२-११-२६", "2026-11-12"),
        ("5 फ़रवरी 27", "2027-02-05"),
        ("2026-11-12", "2026-11-12"),
        ("12/05/68", None),  # a birth in 1968, not a stay in 2068
        ("12 नवंबर 68", None),
        ("40 नवंबर 2026", None),
        ("12 कमरा 2026", None),
    ],
)
def test_dates_as_people_write_them(text: str, iso: str | None) -> None:
    assert canonical(Kind.DATE, plain(Kind.DATE, text)) == iso


@pytest.mark.parametrize(
    ("kind", "text", "value"),
    [
        (Kind.AMOUNT, "₹ १,०८,०००/-", "108000"),
        (Kind.AMOUNT, "15,000/-", "15000"),
        (Kind.INTEGER, "५८ वर्ष", "58"),
        (Kind.CODE, "sg/२०२६/०१७", "SG/2026/017"),
        (Kind.SEX, "पुरुष", "M"),
        (Kind.SEX, "58 वर्ष / स्त्री", "F"),
        (Kind.SEX, "F", "F"),
        (Kind.SEX, "पुरुष/महिला", None),  # the printed form, with nothing chosen
    ],
)
def test_numbers_and_a_sex(kind: Kind, text: str, value: str | None) -> None:
    assert canonical(kind, plain(kind, text)) == value
