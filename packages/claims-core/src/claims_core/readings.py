"""What one page says, with provenance on every value (AGENTS.md rule 2)."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from claims_core.contract import DocType
from claims_core.fields import DOC_FIELDS, canonical
from claims_core.normalise import clean_text, parse_amount
from claims_core.ocr import Box


class Method(StrEnum):
    """Who read a value. AGREED means the vision model and OCR read the same thing."""

    OCR = "ocr"
    LLM = "llm"
    AGREED = "llm+ocr"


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
        return self.method is Method.AGREED or self.alternative is not None


@dataclass(frozen=True)
class LineItem:
    description: str
    raw_amount: str
    amount: Decimal | None
    method: Method
    confidence: float
    box: Box | None = None
    alternative: str | None = None  # the other reader's different amount


@dataclass(frozen=True)
class PageReading:
    page_id: str
    doc_type: DocType
    fields: Mapping[str, FieldReading] = field(default_factory=dict)
    line_items: tuple[LineItem, ...] = ()

    def value(self, name: str) -> str | None:
        reading = self.fields.get(name)
        return reading.value if reading else None

    def line_sum(self) -> Decimal | None:
        """Sum of the bill's line amounts, or None if there are no lines or one is unreadable."""
        amounts = [item.amount for item in self.line_items]
        if not amounts or any(amount is None for amount in amounts):
            return None
        return sum((a for a in amounts if a is not None), Decimal(0))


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
    for spec in DOC_FIELDS[doc_type]:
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
