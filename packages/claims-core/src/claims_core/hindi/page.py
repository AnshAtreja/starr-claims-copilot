"""A page in Hindi, read by two models, as the English values the rest of the system works on.

OCR reads no Hindi, so a second model takes its place as the second reader (ADR-0007). A value is
sure when both models read the same words and code knows what they mean. What is not sure keeps its
best reading, and an officer is asked to compare it with the page, as for any other value.

Two models can also make the same mistake. That happens on pages that are hard to read, and those
show it: the readers differ on some other number there. Then no number of the page is sure.
"""

from collections.abc import Sequence
from dataclasses import replace
from typing import TypeGuard

from claims_core.contract import DocType
from claims_core.day_care import FIELD as DAY_CARE
from claims_core.fields import DOC_FIELDS, NUMBERS, FieldSpec
from claims_core.hindi.charges import read_charges
from claims_core.hindi.names import same_name
from claims_core.hindi.reading import HindiPage, Written
from claims_core.hindi.script import is_hindi
from claims_core.hindi.translate import Translator
from claims_core.hindi.words import WordList
from claims_core.merge import DOUBTFUL, GROUNDED
from claims_core.readings import FieldReading, LineItem, Method, PageReading
from claims_core.terms import TermTable

PATIENT = ("patient_name", "member_name")
TOTAL = "printed_total"


def in_english(
    first: PageReading, second: HindiPage | None, words: WordList, terms: TermTable
) -> PageReading:
    """`first` is the page as any page is read; `second` is None when no model could read it again.
    Then code translates what it knows, and every value in Hindi is one to compare with the page."""
    translate = Translator(words, terms)
    fields = dict(first.fields)
    for spec in DOC_FIELDS[first.doc_type]:
        found = _field(spec, fields.pop(spec.name, None), second, translate)
        if found is not None:
            fields[spec.name] = found
    items, total = read_charges(first.line_items, second, fields.get(TOTAL), translate)
    if total is not None:
        fields[TOTAL] = total
    lines = second.lines if second else ()
    page = PageReading(first.page_id, first.doc_type, fields, items, lines)
    return _with_day_care(_doubt_numbers(page) if second and page.hard_to_read else page, words)


def _doubt_numbers(page: PageReading) -> PageReading:
    """All of them are to be compared with the page, except what OCR read as well: it does not make
    the mistakes of a model."""
    names = {spec.name for spec in DOC_FIELDS[page.doc_type] if spec.kind in NUMBERS}
    fields = {n: _doubted(found) if n in names else found for n, found in page.fields.items()}
    return replace(page, fields=fields, line_items=tuple(map(_doubted, page.line_items)))


def _doubted[T: (FieldReading, LineItem)](number: T) -> T:
    if number.method is Method.AGREED:
        return number
    return replace(number, confidence=min(number.confidence, DOUBTFUL))


def spelled_as_printed(reading: PageReading, printed: Sequence[str]) -> PageReading:
    """A name in Hindi has no Latin spelling of its own. It takes the one that another page of the
    claim prints, if both sound the same: "Laxmi" as on the ID card, not "Lakshmi". If none does, an
    officer compares the name with the page."""
    fields = dict(reading.fields)
    for name in PATIENT:
        found = fields.get(name)
        if printed and found is not None and is_hindi(found.raw):
            fields[name] = _as_printed(found, printed)
    return replace(reading, fields=fields)


def _as_printed(found: FieldReading, printed: Sequence[str]) -> FieldReading:
    for seen in (found.raw, *found.seen):
        spelling = next((p for p in printed if same_name(p, seen)), None)
        if spelling is not None:
            other = found.value if seen == found.alternative else found.alternative
            return replace(found, value=spelling, alternative=other if other != spelling else None)
    return replace(found, confidence=min(found.confidence, DOUBTFUL))


def _field(
    spec: FieldSpec, once: FieldReading | None, page: HindiPage | None, translate: Translator
) -> FieldReading | None:
    again = page.fields.get(spec.name) if page else None
    if once is not None and once.method is Method.OCR:
        once = None  # what OCR alone saw on a page in Hindi is noise
    if once is None and again is None:
        return None
    if _reads_as_on_any_page(once) and (page is None or once.method.twice):
        return once
    readings = [w for w in (again, Written(once.raw) if once else None) if w is not None]
    meanings = [(w, translate.field(spec, w)) for w in readings]
    meanings.sort(key=lambda one: one[1].english is None)  # a reading without a value comes last
    (written, meaning), *other = meanings
    agreed = bool(other) and translate.same_field(spec, written.text, other[0][0].text)
    otherwise = other[0][1].english if other and not agreed else meaning.instead
    return FieldReading(
        spec.name, written.text, meaning.english,
        Method.MODELS if agreed else Method.LLM,
        GROUNDED if agreed and meaning.sure else DOUBTFUL,
        (once.box if once else None) or (page.place(written.text) if page else None),
        otherwise if otherwise != meaning.english else None,
    )  # fmt: skip


def _reads_as_on_any_page(once: FieldReading | None) -> TypeGuard[FieldReading]:
    """In Latin letters or digits, with a value. The date "14/8/26" has none yet: its year is short,
    as it is by hand, and only `translate` reads that."""
    return once is not None and once.value is not None and not is_hindi(once.raw)


def _with_day_care(reading: PageReading, words: WordList) -> PageReading:
    """The words "day care" on a discharge summary, one of the two signs of a day-care claim
    (CR-001), wherever they stand on the page."""
    if reading.doc_type is not DocType.DISCHARGE_SUMMARY or DAY_CARE in reading.fields:
        return reading
    texts = [(line.written, line.box) for line in reading.lines]
    texts += [(found.raw, found.box) for found in reading.fields.values()]
    for text, box in texts:
        if any(word[0] == "day care" for word in words.known(text)):
            said = FieldReading(DAY_CARE, text, "day care", Method.LLM, DOUBTFUL, box)
            return replace(reading, fields={**reading.fields, DAY_CARE: said})
    return reading
