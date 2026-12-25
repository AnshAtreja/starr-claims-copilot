"""Builds synthetic OCR pages, so reader tests need no images, no OCR engine and no claim data."""

from collections.abc import Callable, Mapping, Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from claims_core.adjudication import BillLine, ClaimInput, ClauseAnswer, Question, Stay, Treatment
from claims_core.bills import EarlierBill, PresentedBill, bill_identities
from claims_core.citations import price_by_table, verify_line
from claims_core.contract import DocType
from claims_core.fields import DOC_FIELDS, canonical
from claims_core.fraud.case import Case
from claims_core.hindi.words import WordList
from claims_core.member import Member
from claims_core.normalise import parse_amount
from claims_core.ocr import Box, OcrPage, OcrWord
from claims_core.policy import RuleBook, Ruleset
from claims_core.readings import FieldReading, LineItem, Method, PageReading
from claims_core.resolve import resolve_claim
from claims_core.terms import TermTable

type PageBuilder = Callable[..., OcrPage]


def build_page(rows: list[str], *, slope: float = 0.0, confidence: float = 0.9) -> OcrPage:
    """One printed row per string. ' || ' starts a second column that the engine reads as a
    separate line (as Tesseract does on two-column ID cards). `slope` tilts the page."""
    words: list[OcrWord] = []
    line = 0
    for number, row in enumerate(rows):
        top = 100 + number * 60
        for column, text in enumerate(row.split(" || ")):
            x = 100 + column * 700
            for token in text.split():
                width = 16 * len(token)
                y = round(top + slope * x)
                words.append(OcrWord(token, confidence, Box(x, y, x + width, y + 30), line))
                x += width + 14
            line += 1
    return OcrPage(2000, 2000, tuple(words), "test-engine")


@pytest.fixture
def make_page() -> PageBuilder:
    return build_page


# --- Fraud: pages as the pipeline hands them to the detectors ---

type Seen = str | tuple[str, str | None]  # both readers' text, or (the model's, OCR's or None)
type ReadingBuilder = Callable[..., PageReading]
type CaseBuilder = Callable[..., Case]


def build_reading(
    doc_type: DocType,
    fields: Mapping[str, Seen],
    lines: Sequence[tuple[str, Seen]] = (),
    *,
    page_id: str = "",
) -> PageReading:
    kinds = {spec.name: spec.kind for spec in DOC_FIELDS[doc_type]}
    readings = {}
    for name, seen in fields.items():
        model, method, ocr = _split(seen)
        value, other = canonical(kinds[name], model), canonical(kinds[name], ocr) if ocr else None
        readings[name] = FieldReading(name, model, value, method, 0.9, alternative=other)
    items = []
    for description, seen in lines:
        model, method, ocr = _split(seen)
        amount = parse_amount(model)
        items.append(LineItem(description, model, amount, method, 0.9, alternative=ocr))
    return PageReading(page_id or f"{doc_type.value}#1", doc_type, readings, tuple(items))


def _split(seen: Seen) -> tuple[str, Method, str | None]:
    return (seen, Method.AGREED, None) if isinstance(seen, str) else (seen[0], Method.LLM, seen[1])


@pytest.fixture
def read() -> ReadingBuilder:
    return build_reading


@pytest.fixture
def make_case() -> CaseBuilder:
    def build(*pages: PageReading, earlier: Sequence[EarlierBill] = ()) -> Case:
        facts = resolve_claim(pages)
        kept = tuple(page for page in pages if page.page_id not in facts.duplicates)
        bills = bill_identities(facts, None)
        return Case(facts, kept, tuple(PresentedBill(bill, tuple(earlier)) for bill in bills))

    return build


# --- Adjudication: the real rulesets, read without claims_infra so these tests stay pure ---

RULESETS = Path(__file__).resolve().parents[3] / "rulesets"

type ClaimBuilder = Callable[..., ClaimInput]


@pytest.fixture(scope="session")
def book() -> RuleBook:
    files = sorted(RULESETS.glob("*.yaml"))
    wording = next(f for f in files if f.name.startswith("wording-"))
    hindi = next(f for f in files if f.name.startswith("hindi-"))
    plans = [f for f in files if f not in (wording, hindi)]
    return RuleBook(
        tuple(Ruleset.model_validate(yaml.safe_load(f.read_text())) for f in plans),
        TermTable.model_validate(yaml.safe_load(wording.read_text())),
        WordList.model_validate(yaml.safe_load(hindi.read_text(encoding="utf-8"))),
    )


@pytest.fixture
def make_claim(book: RuleBook) -> ClaimBuilder:
    """A claim as the rules see it. Lines are (description, amount) and are placed by the real
    wording table; anything it cannot place stays unresolved."""

    def build(
        plan: str = "smart",
        lines: Sequence[tuple[str, str | None]] = (),
        *,
        sum_insured: str | None = "1000000",
        room: tuple[str, str, int] | None = ("Single room", "18000", 6),
        admission: date | None = date(2026, 11, 21),
        discharge: date | None = date(2026, 11, 27),
        diagnosis: str | None = "Dengue fever",
        icd10: str | None = None,
        procedure: str | None = None,
        hospital: str | None = None,
        age: int | None = 50,
        first_start: date | None = None,
        answers: Mapping[Question, ClauseAnswer] | None = None,
        says_day_care: bool = False,
        network: bool | None = None,
    ) -> ClaimInput:
        ruleset = book.ruleset(plan, admission)
        assert ruleset is not None
        priced = []
        for position, (description, amount) in enumerate(lines):
            line = BillLine(
                "bill.pdf#1", position, description, Decimal(amount) if amount else None
            )
            priced.append(
                price_by_table(line, book.terms, ruleset) or verify_line(line, None, ruleset)
            )
        member = Member(plan, Decimal(sum_insured) if sum_insured else None, age, first_start)
        room_type, rate, days = room if room else (None, None, None)
        stay = Stay(admission, discharge, room_type, Decimal(rate) if rate else None, days)
        treatment = Treatment(diagnosis, icd10, procedure, hospital)
        return ClaimInput(
            ruleset, book.terms, member, stay, treatment, tuple(priced), answers or {},
            says_day_care=says_day_care, network=network,
        )  # fmt: skip

    return build
