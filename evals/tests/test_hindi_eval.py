"""make eval-hindi: made-up claims with papers in Hindi, before and after the stage that reads them.

The two readers here copy the pages without a mistake, and say in English only what was treated. So
this shows that the labels fit the pages, and that code brings a right copy to the right decision.
How well the models copy is what the paid run measures.
"""

import asyncio
import re
import shutil
from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from claims_core.contract import Decision, DocType
from claims_core.hindi.reading import Charge, HindiPage, Written
from claims_core.readings import PageReading, WrittenLine, reading_from_text
from claims_evals.budget import SpendGuard
from claims_evals.chat_cases import OR
from claims_evals.configs import RULESETS, CallCollector
from claims_evals.hindi import main, run_cases
from claims_evals.hindi_cases import (
    BadlyPhotographed,
    Case,
    InOtherHands,
    Tried,
    compare,
    copied,
    load_cases,
)
from claims_evals.report_hindi import as_it_should_be, write_report
from claims_infra.bills import InMemoryBillRegister
from claims_infra.documents.ocr import TesseractOcr
from claims_infra.rulesets import load_rulebook
from claims_worker.context import Deps

CASES, HANDS, BOOK = load_cases(), load_cases(InOtherHands), load_rulebook(RULESETS)
KINDS = {
    "bill": DocType.BILL, "summary": DocType.DISCHARGE_SUMMARY, "card": DocType.ID_CARD,
}  # fmt: skip

DIGIT = "[0-9०-९]"
ANY, DATE = "(.+)", f"(.*{DIGIT}.*)"
LABELS = (
    ("patient_name", "(?:(?:रोगी|मरीज़) का )?नाम|मरीज़", ANY),
    ("age", "उम्र|आयु", ANY),
    ("sex", "लिंग", ANY),
    ("policy_number", r"पॉलिसी(?: नं\.)?", ANY),
    ("bill_date", r"दिनांक|ता\.", DATE),
    ("admission_date", "भर्ती(?: की तारीख)?", DATE),
    ("discharge_date", "छुट्टी(?: की तारीख)?", DATE),
    ("diagnosis", "निदान|बीमारी|रोग", ANY),
    ("procedure", "प्रक्रिया|इलाज", ANY),
)
AMOUNT = re.compile(f"{DIGIT}[0-9०-९,]*")
ROOM = re.compile(
    f"(?:कमरा: |वार्ड: )?(.*?),? ({DIGIT}[0-9०-९,]*) (?:प्रतिदिन,|रोज़,|x) ({DIGIT}+) दिन"
)

type Copy = tuple[dict[str, str], tuple[tuple[str, str], ...]]  # the fields, and the charges


def copy(lines: Sequence[str]) -> Copy:
    """What a reader that makes no mistake copies from a page in Hindi."""
    fields, charges = {"hospital": lines[0]}, []
    for line in lines[1:]:
        cells = [cell.strip() for cell in line.split("|")]
        if AMOUNT.fullmatch(cells[-1]):
            charges.append((cells[0], cells[-1]))
        elif room := ROOM.fullmatch(line):
            fields |= dict(zip(("room_type", "room_rate", "room_days"), room.groups(), strict=True))
        else:
            fields = dict(_labelled(cells)) | fields
    if charges:
        fields["printed_total"] = charges.pop()[1]
    return fields, tuple(charges)


def _labelled(cells: Sequence[str]) -> Iterator[tuple[str, str]]:
    for cell in cells:
        for name, label, value in LABELS:
            if found := re.fullmatch(rf"(?:{label})\s*[:-]?\s+{value}", cell):
                yield name, found[1]


class FirstReader:
    """Copies the pages in Hindi. The others are left to OCR, which can read them."""

    def __init__(self, case: Case) -> None:
        self.case = case

    async def classify(self, page_id: str, image: bytes) -> DocType:
        return KINDS[side_of(page_id)]

    async def read(
        self, page_id: str, image: bytes, doc_type: DocType, *, reread: bool = False
    ) -> PageReading:
        written = self.case.written.get(side_of(page_id))
        fields, charges = copy(written) if written else ({}, ())
        if doc_type is DocType.ID_CARD:
            fields["member_name"] = self.case.patient
        return reading_from_text(page_id, doc_type, fields, charges)


class SecondReader:
    def __init__(self, case: Case) -> None:
        self.case = case

    async def read(self, page_id: str, image: bytes, doc_type: DocType) -> HindiPage:
        written = self.case.written[side_of(page_id)]
        fields, charges = copy(written)
        treated = {"diagnosis": self.case.diagnosis, "procedure": self.case.procedure}
        english = {name: first_words(label) for name, label in treated.items()}
        return HindiPage(
            {name: Written(text, english.get(name)) for name, text in fields.items()},
            tuple(Charge(Written(what), amount) for what, amount in charges),
            tuple(WrittenLine(line.replace("|", " "), "") for line in written),
        )


def first_words(label: str) -> str:
    return " ".join(item.split(OR)[0] for item in label.split(", "))


def side_of(page_id: str) -> str:
    return page_id.partition(".")[0]


def deps(case: Case) -> Deps:
    first, second = FirstReader(case), SecondReader(case)
    return Deps(TesseractOcr(), first, BOOK, InMemoryBillRegister(), hindi=second)


def try_all(cases: Sequence[Case]) -> list[Tried]:
    """Every claim, with readers that copy its pages without a mistake."""
    if shutil.which("tesseract") is None:
        pytest.skip("tesseract is not installed")

    async def run_all() -> list[Tried]:
        guard = SpendGuard(None)
        one_by_one = [await run_cases([case], deps(case), guard, CallCollector()) for case in cases]
        return [one for ones in one_by_one for one in ones]

    return asyncio.run(run_all())


@pytest.fixture(scope="module")
def tried() -> list[Tried]:
    return try_all(CASES)


@pytest.fixture(scope="module")
def in_other_hands() -> list[Tried]:
    return try_all(HANDS)


@pytest.mark.parametrize(("cases", "how_many"), [(CASES, 7), (HANDS, 6)])
def test_every_page_in_hindi_has_its_picture(cases: Sequence[Case], how_many: int) -> None:
    assert len(cases) == how_many
    pictures = {case.picture(side) for case in cases for side in case.written}
    assert pictures == set(next(iter(pictures)).parent.iterdir())


def test_a_right_copy_gives_every_value_in_the_labels(
    tried: list[Tried], in_other_hands: list[Tried]
) -> None:
    for one in (*tried, *in_other_hands):
        pages = one.pages()
        assert pages.keys() == one.case.written.keys()
        for side, page in pages.items():
            assert page.reading is not None
            values = compare(one.case, side, page.reading)
            assert [value for value in values if not value.right] == [], one.case.id
            same, of = copied(one.case, side, page.reading)
            assert same == of > 0


def test_every_claim_ends_as_worked_out_by_hand(tried: list[Tried]) -> None:
    """Two of them need a model that places a line or settles a clause, as they would in English.
    There is none here, so they go to an officer."""
    wrong = {
        one.case.id: one.after.outcome.decision
        for one in tried
        if one.after and one.after.outcome and not as_it_should_be(one.case, one.after)
    }
    assert wrong == {"HI-1": Decision.QUERY, "HI-6": Decision.QUERY}


def test_the_report_shows_no_wrong_value_for_a_right_copy(
    tried: list[Tried], tmp_path: Path
) -> None:
    path = write_report(tried, tmp_path, date(2026, 12, 25), "default", Decimal(88))
    text = path.read_text()
    assert path.name == "2026-12-25-hindi.md"
    assert "Values that are not right" not in text
    assert re.search(r"\*\*All\*\* .* \| 0 \| 0 \| 0 \|", text)  # not found, wrong, wrong unmarked
    assert "| After | 5/7 |" in text


def test_the_report_tells_a_wrong_value_from_one_that_was_not_found(
    tried: list[Tried], tmp_path: Path
) -> None:
    one = next(one for one in tried if one.case.id == "HI-7")
    label = one.case.model_copy(update={"hospital": "Usha Heart Centre", "instead": {"age": "61"}})
    page = one.pages()["summary"]
    assert page.reading is not None
    fields = {k: v for k, v in page.reading.fields.items() if k != "admission_date"}
    changed = replace(page, reading=replace(page.reading, fields=fields))
    assert one.after is not None
    after = replace(one.after, pages=[changed])
    text = write_report([Tried(label, None, after)], tmp_path, date(2026, 12, 25), "default",
                        Decimal(88)).read_text()  # fmt: skip
    assert "HI-7 summary, admission date: should be *2027-01-19*, was not found\n" in text
    assert "HI-7 summary, age: should be *61*, was *60*, unmarked\n" in text
    assert "| 1 | 0 | 2 |\n| **All**" in text


def test_a_bad_photo_is_small_and_always_the_same_one() -> None:
    once, again = (load_cases(BadlyPhotographed)[0].photo("bill") for _ in range(2))
    assert once == again != CASES[0].photo("bill")
    with Image.open(BytesIO(once)) as bad, Image.open(CASES[0].picture("bill")) as good:
        assert bad.width < good.width / 2


def test_the_report_on_bad_photos_says_so(tried: list[Tried], tmp_path: Path) -> None:
    hard = [replace(tried[0], case=load_cases(BadlyPhotographed)[0])]
    path = write_report(hard, tmp_path, date(2026, 12, 25), "default", Decimal(88))
    assert path.name == "2026-12-25-hindi-bad-photos.md"
    text = path.read_text()
    assert 'make eval-hindi ARGS="--bad-photos --claims HI-1"' in text
    assert "bad phone photo" in text
    assert "**Not tried here:** HI-2, HI-3, HI-4, HI-5, HI-6, HI-7." in text


def test_a_paid_run_needs_a_budget() -> None:
    with pytest.raises(SystemExit):
        main(["--allow-spend"])
