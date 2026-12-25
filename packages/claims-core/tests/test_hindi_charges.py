"""The bill lines of a page in Hindi: two readings made one, with the printed total as the judge."""

from collections.abc import Iterator
from decimal import Decimal

import pytest

from claims_core.contract import DocType
from claims_core.hindi.charges import read_charges
from claims_core.hindi.reading import Charge, HindiPage, Written
from claims_core.hindi.translate import Translator
from claims_core.merge import DOUBTFUL, GROUNDED
from claims_core.ocr import Box
from claims_core.policy import RuleBook
from claims_core.readings import FieldReading, LineItem, Method, WrittenLine, reading_from_text

THEATRE, SURGEON = "ऑपरेशन थिएटर शुल्क", "सर्जन की फीस"
MEDICINES, GLOVES = "दवाइयाँ", "दस्ताने"
ENGLISH = {THEATRE: "Operation theatre charges", SURGEON: "Surgeon's fee",
           MEDICINES: "Medicines", GLOVES: "Gloves"}  # fmt: skip

type Lines = tuple[tuple[str, str], ...]
BILL: Lines = ((THEATRE, "15,000"), (SURGEON, "20,000"), (MEDICINES, "4,500"), (GLOVES, "500"))


def first(lines: Lines) -> tuple[LineItem, ...]:
    return reading_from_text("bill#1", DocType.BILL, {}, lines).line_items


def second(lines: Lines, *on_the_page: WrittenLine) -> HindiPage:
    charges = tuple(Charge(Written(text, ENGLISH.get(text)), amount) for text, amount in lines)
    return HindiPage(charges=charges, lines=on_the_page)


def total(value: str, other: str | None = None, method: Method = Method.MODELS) -> FieldReading:
    return FieldReading("printed_total", value, value, method, DOUBTFUL, alternative=other)


@pytest.fixture
def translate(book: RuleBook) -> Translator:
    return Translator(book.hindi, book.terms)


def test_two_models_that_read_the_same_are_sure_of_every_line(translate: Translator) -> None:
    items, _ = read_charges(first(BILL), second(BILL), total("40000"), translate)
    assert [item.description for item in items] == list(ENGLISH.values())
    assert [item.written for item in items] == list(ENGLISH)
    assert {(item.method, item.confidence) for item in items} == {(Method.MODELS, GROUNDED)}


def test_the_printed_total_says_who_probably_read_a_digit_right(translate: Translator) -> None:
    misread: Lines = (
        (THEATRE, "15,000"),
        (SURGEON, "26,000"),
        (MEDICINES, "4,500"),
        (GLOVES, "500"),
    )
    for one, other in ((BILL, misread), (misread, BILL)):
        items, printed = read_charges(first(one), second(other), total("40000"), translate)
        assert [item.amount for item in items] == [15_000, 20_000, 4_500, 500]
        assert items[1].alternative == "26,000"  # the officer still sees what the other one read
        assert [item.confidence for item in items] == [GROUNDED, DOUBTFUL, GROUNDED, GROUNDED]
        assert printed is not None
        assert printed.value == "40000"


def test_the_lines_say_who_probably_read_the_total_right(translate: Translator) -> None:
    items, printed = read_charges(first(BILL), second(BILL), total("46000", "40000"), translate)
    assert printed is not None
    assert (printed.value, printed.alternative) == ("40000", "46000")
    assert printed.confidence == DOUBTFUL
    assert len(items) == 4


def test_a_misread_of_one_model_is_never_shown_as_sure(translate: Translator) -> None:
    """Each digit of the bill, changed to each other digit in one of the two copies. Also on a bill
    that does not add up: there "46,500" for "40,500" makes it right, and that proves nothing."""
    for printed in ("40,000", "46,000"):
        truth = [amount for _, amount in (*BILL, ("total", printed))]
        for at, misread in _one_digit_wrong(truth):
            changed = [*truth[:at], misread, *truth[at + 1 :]]
            for one, other in ((truth, changed), (changed, truth)):
                items, seen = read_charges(
                    first(_bill(one)), second(_bill(other)), _read_as(one[-1], other[-1]), translate
                )
                assert seen is not None
                shown = [*items, seen]
                assert [thing.confidence for thing in shown].index(DOUBTFUL) == at, misread


def _one_digit_wrong(amounts: list[str]) -> Iterator[tuple[int, str]]:
    for at, amount in enumerate(amounts):
        for place, digit in enumerate(amount):
            for other in "0123456789" if digit.isdigit() else "":
                if other != digit:
                    yield at, amount[:place] + other + amount[place + 1 :]


def _bill(amounts: list[str]) -> Lines:
    return tuple((text, amount) for (text, _), amount in zip(BILL, amounts, strict=False))


def _read_as(one: str, other: str) -> FieldReading:
    """The printed total as `hindi/page.py` hands it on: sure if both copies have the same."""
    ours, theirs = (amount.replace(",", "") for amount in (one, other))
    same = ours == theirs
    return FieldReading(
        "printed_total", theirs, theirs, Method.MODELS if same else Method.LLM,
        GROUNDED if same else DOUBTFUL, alternative=None if same else ours,
    )  # fmt: skip


def test_two_ways_to_add_up_leave_the_question_open(translate: Translator) -> None:
    """15,000 + 26,000 is 26,000 + 15,000: the total cannot tell which line was misread."""
    one: Lines = ((THEATRE, "15,000"), (SURGEON, "15,000"))
    other: Lines = ((THEATRE, "26,000"), (SURGEON, "26,000"))
    items, _ = read_charges(first(one), second(other), total("41000"), translate)
    assert [(item.amount, item.alternative) for item in items] == [(26_000, "15,000")] * 2
    assert {item.confidence for item in items} == {DOUBTFUL}


def test_a_bill_that_never_adds_up_keeps_both_readings(translate: Translator) -> None:
    misread: Lines = (
        (THEATRE, "15,000"),
        (SURGEON, "26,000"),
        (MEDICINES, "4,500"),
        (GLOVES, "500"),
    )
    items, printed = read_charges(first(BILL), second(misread), total("90000"), translate)
    assert [item.confidence for item in items] == [GROUNDED, DOUBTFUL, GROUNDED, GROUNDED]
    assert (items[1].amount, items[1].alternative) == (26_000, "20,000")
    assert printed == total("90000")


def test_a_line_that_one_model_missed_counts_if_the_total_needs_it(translate: Translator) -> None:
    without = BILL[:3]
    for one, other in ((BILL, without), (without, BILL)):
        items, printed = read_charges(
            first(one), second(other), _read_as("40,000", "40,000"), translate
        )
        assert sorted(item.amount or 0 for item in items) == [500, 4_500, 15_000, 20_000]
        assert [item.written for item in items if item.confidence == DOUBTFUL] == [GLOVES]
        assert printed == _read_as("40,000", "40,000")


def test_a_line_left_out_because_of_the_total_puts_the_total_in_doubt(
    translate: Translator,
) -> None:
    """There is no line left that could ask the officer to look."""
    for one, other in ((BILL, BILL[:3]), (BILL[:3], BILL)):
        items, printed = read_charges(
            first(one), second(other), _read_as("39,500", "39,500"), translate
        )
        assert GLOVES not in [item.written for item in items]
        assert printed is not None
        assert (printed.value, printed.confidence) == ("39500", DOUBTFUL)


def test_a_line_that_one_model_missed_is_shown_while_nobody_knows(translate: Translator) -> None:
    items, _ = read_charges(first(BILL), second(BILL[:3]), None, translate)
    assert items[-1].written == GLOVES
    assert items[-1].confidence == DOUBTFUL


def test_a_line_read_quite_differently_is_found_by_its_amount(translate: Translator) -> None:
    """One line, not two; but its words were not read the same, so they are not sure."""
    other: Lines = (*BILL[:3], ("दरवाजे", "500"))
    items, _ = read_charges(first(other), second(BILL), total("40000"), translate)
    assert [item.amount for item in items] == [15_000, 20_000, 4_500, 500]
    assert (items[3].description, items[3].confidence) == ("Gloves", DOUBTFUL)


def test_two_lines_with_the_same_words_are_paired_by_amount(translate: Translator) -> None:
    lines: Lines = ((MEDICINES, "4,500"), (MEDICINES, "700"))
    turned = tuple(reversed(lines))
    items, _ = read_charges(first(turned), second(lines), None, translate)
    assert [(item.amount, item.method) for item in items] == [
        (Decimal(4_500), Method.MODELS), (Decimal(700), Method.MODELS),
    ]  # fmt: skip


def test_an_amount_that_one_model_could_not_read_is_the_others(translate: Translator) -> None:
    smudged: Lines = ((THEATRE, "15,000"), (SURGEON, "?"), (MEDICINES, "4,500"), (GLOVES, "500"))
    for one, other in ((BILL, smudged), (smudged, BILL)):
        items, _ = read_charges(first(one), second(other), total("40000"), translate)
        assert (items[1].amount, items[1].raw_amount) == (20_000, "20,000")
        assert items[1].confidence == DOUBTFUL  # the bill adds up with it, but one model saw it


def test_when_nothing_can_be_read_nothing_is_made_up(translate: Translator) -> None:
    smudged: Lines = ((THEATRE, "?"), (MEDICINES, "4,500"))
    items, _ = read_charges(first(smudged), second(smudged), total("19500"), translate)
    assert (items[0].amount, items[0].confidence) == (None, DOUBTFUL)


def test_a_line_in_latin_letters_that_ocr_read_too_stays_as_it_is(translate: Translator) -> None:
    room = LineItem("Room rent", "6,000", Decimal(6_000), Method.AGREED, 0.95, Box(1, 2, 3, 4))
    page = second((("Room rent", "8,000"), (MEDICINES, "4,500")))
    items, _ = read_charges((room, *first(BILL[2:3])), page, total("10500"), translate)
    assert items[0] == room


def test_without_a_second_model_code_translates_and_nothing_in_hindi_is_sure(
    translate: Translator,
) -> None:
    items, _ = read_charges(first(BILL), None, total("40000"), translate)
    assert [item.description for item in items] == [
        "Operation theatre",
        "Surgeon",
        "Medicines",
        "Gloves",
    ]
    assert {(item.method, item.confidence) for item in items} == {(Method.LLM, DOUBTFUL)}


def test_what_ocr_alone_saw_on_such_a_page_is_noise(translate: Translator) -> None:
    noise = LineItem("ee aa 12", "12", Decimal(12), Method.OCR, 0.5)
    items, _ = read_charges((noise,), second(BILL), total("40000"), translate)
    assert len(items) == 4


def test_a_line_is_found_on_the_page_by_its_words_and_amount(translate: Translator) -> None:
    here, there = Box(0, 0, 9, 9), Box(0, 20, 9, 29)
    page = second(
        ((MEDICINES, "4,500"), (MEDICINES, "700")),
        WrittenLine("1. दवाइयां   4,500", "", here), WrittenLine("2. दवाइयां   700", "", there),
    )  # fmt: skip
    items, _ = read_charges((), page, None, translate)
    assert [item.box for item in items] == [here, there]


def test_a_page_read_too_badly_is_not_solved_like_a_puzzle(translate: Translator) -> None:
    """With nine lines open there are 512 ways, and some would add up by chance."""
    many: Lines = tuple((f"{MEDICINES} {n}", str(100 + n)) for n in range(9))
    items, _ = read_charges((), second(many), total(str(sum(100 + n for n in range(9)))), translate)
    assert {item.confidence for item in items} == {DOUBTFUL}
