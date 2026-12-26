"""What one page says, with provenance on every value (AGENTS.md rule 2)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from claims_core.contract import DocType
from claims_core.fields import DOC_FIELDS, NUMBERS, asked_of_model, canonical
from claims_core.hindi.script import is_hindi
from claims_core.normalise import clean_text, parse_amount
from claims_core.ocr import Box


class Method(StrEnum):
    """Who read a value. AGREED means the vision model and OCR read the same thing; MODELS that two
    models did, on a page in Hindi, which OCR cannot read (ADR-0017)."""

    OCR = "ocr"
    LLM = "llm"
    AGREED = "llm+ocr"
    MODELS = "llm+llm"

    @property
    def twice(self) -> bool:
        return self in (Method.AGREED, Method.MODELS)


@dataclass(frozen=True)
class FieldReading:
    name: str
    raw: str  # as the reader copied it
    value: str | None  # canonical form (fields.canonical); None when the text could not be parsed
    method: Method
    confidence: float  # 0 to 1
    box: Box | None = None  # where it is on the page, for the workbench highlight
    alternative: str | None = None  # the other reader's different value, kept for the officer

    @property
    def seen(self) -> tuple[str, ...]:
        """Every value a reader saw here: the chosen one, then the other reader's if different."""
        return tuple(value for value in (self.value, self.alternative) if value is not None)

    @property
    def read_twice(self) -> bool:
        """Both readers read a value here, whether or not they agree."""
        return self.method.twice or self.alternative is not None


@dataclass(frozen=True)
class LineItem:
    description: str
    raw_amount: str
    amount: Decimal | None
    method: Method
    confidence: float
    box: Box | None = None
    alternative: str | None = None  # the other reader's different amount
    written: str | None = None  # the charge as it stands on the page, when that is not English


@dataclass(frozen=True)
class WrittenLine:
    """One line of a page in Hindi, as it stands there, with a model's English for the officer."""

    written: str
    english: str
    box: Box | None = None


@dataclass(frozen=True)
class PageReading:
    page_id: str
    doc_type: DocType
    fields: Mapping[str, FieldReading] = field(default_factory=dict)
    line_items: tuple[LineItem, ...] = ()
    lines: tuple[WrittenLine, ...] = ()  # the whole page, only when it is in Hindi

    @property
    def in_hindi(self) -> bool:
        """Whether a model copied Hindi letters from it, also once its values are in English."""
        texts = [reading.raw for reading in self.fields.values()]
        texts += [item.written or item.description for item in self.line_items]
        return bool(self.lines) or any(map(is_hindi, texts))

    @property
    def hard_to_read(self) -> bool:
        """A page in Hindi with a number that its two readers did not read alike. On such a page
        they also misread numbers alike, so two equal copies prove nothing there (ADR-0017)."""
        numbers: list[FieldReading | LineItem] = [*self.line_items]
        for spec in DOC_FIELDS[self.doc_type]:
            if spec.kind in NUMBERS and spec.name in self.fields:
                numbers.append(self.fields[spec.name])
        return self.in_hindi and not all(number.method.twice for number in numbers)

    def value(self, name: str) -> str | None:
        reading = self.fields.get(name)
        return reading.value if reading else None

    def line_sum(self) -> Decimal | None:
        return line_sum(self.line_items)


def line_sum(items: Sequence[LineItem]) -> Decimal | None:
    """Sum of a bill's line amounts, or None if there are no lines or one is unreadable."""
    amounts = [item.amount for item in items if item.amount is not None]
    return sum(amounts, Decimal(0)) if amounts and len(amounts) == len(items) else None


MODEL_CONFIDENCE = 0.7  # before merging: a vision model reports no calibrated confidence


def reading_from_text(
    page_id: str,
    doc_type: DocType,
    fields: Mapping[str, str | None],
    items: tuple[tuple[str, str], ...] = (),
) -> PageReading:
    """A model's raw copy of a page (field -> printed text, plus bill lines) as a PageReading.

    The model only copies text; parsing it into dates and amounts happens here, in code.
    """
    readings: dict[str, FieldReading] = {}
    for spec in asked_of_model(doc_type):
        raw = clean_text(fields.get(spec.name) or "")
        if raw:
            value = canonical(spec.kind, raw)
            readings[spec.name] = FieldReading(spec.name, raw, value, Method.LLM, MODEL_CONFIDENCE)
    lines = tuple(
        LineItem(clean_text(text), amount, parse_amount(amount), Method.LLM, MODEL_CONFIDENCE)
        for text, amount in items
        if clean_text(text)
    )
    return PageReading(page_id, doc_type, readings, lines)
