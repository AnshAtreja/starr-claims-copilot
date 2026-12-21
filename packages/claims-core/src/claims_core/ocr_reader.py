"""The OCR reading of a page: labelled values found on visual rows, plus the bill's lines.

It is the free second reader. It needs no model, its boxes are exact, and where it agrees with
the vision model the value is trusted more (ADR-0007). In the OCR-only eval configuration it is
the only reader, which gives the baseline every model route is compared against.
"""

import re
from dataclasses import dataclass

from claims_core.contract import DocType
from claims_core.fields import DOC_FIELDS, FieldSpec, canonical
from claims_core.normalise import clean_text, parse_amount
from claims_core.ocr import OcrPage, OcrRow, OcrWord, union_all
from claims_core.readings import FieldReading, LineItem, Method, PageReading

_AMOUNT_TOKEN = re.compile(r"^(?:Rs\.?|₹)?\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?$")
_ITEMS_HEADER = re.compile(r"particulars|description", re.IGNORECASE)
_ITEMS_END = re.compile(r"^\W*(?:grand\s+)?total\b", re.IGNORECASE)


@dataclass(frozen=True)
class _Hit:
    row: OcrRow
    value_start: int  # character offsets in row.text
    value_end: int
    score: int  # 2 if the label starts the row, +1 if a colon follows it


def read_page_with_ocr(page: OcrPage, doc_type: DocType, page_id: str) -> PageReading:
    specs = DOC_FIELDS[doc_type]
    others = [_label_regex(label, colon=True) for spec in specs for label in spec.labels]
    fields: dict[str, FieldReading] = {}
    for spec in specs:
        reading = _read_field(page, spec, others)
        if reading is not None:
            fields[spec.name] = reading
    items = read_line_items(page) if doc_type is DocType.BILL else ()
    return PageReading(page_id, doc_type, fields, items)


def _label_regex(label: str, *, colon: bool) -> re.Pattern[str]:
    tail = r"\s*:" if colon else r"\s*[:.\-]?"
    return re.compile(rf"(?<![A-Za-z])(?:{label})(?![A-Za-z]){tail}\s*", re.IGNORECASE)


def _read_field(
    page: OcrPage, spec: FieldSpec, others: list[re.Pattern[str]]
) -> FieldReading | None:
    hit = _find_label(page, spec, others) if spec.labels else _header(page)
    if hit is None:
        return None
    start, end = hit.value_start, hit.value_end
    if spec.pick:
        picked = re.search(spec.pick, hit.row.text[start:end], re.IGNORECASE)
        if picked is None:
            return None
        start, end = start + picked.start(1), start + picked.end(1)
    words = _words_between(hit.row, start, end)
    raw = clean_text(hit.row.text[start:end])
    if not raw or not words:
        return None
    confidence = sum(w.confidence for w in words) / len(words)
    box = union_all(w.box for w in words)
    return FieldReading(spec.name, raw, canonical(spec.kind, raw), Method.OCR, confidence, box)


def _find_label(page: OcrPage, spec: FieldSpec, others: list[re.Pattern[str]]) -> _Hit | None:
    """The best row for the first of the field's labels that appears anywhere on the page."""
    for label in spec.labels:
        regex = _label_regex(label, colon=False)
        hits = [hit for row in page.rows if (hit := _hit(row, regex, others)) is not None]
        if hits:
            return max(hits, key=lambda h: h.score)  # max keeps the top-most of equal scores
    return None


def _hit(row: OcrRow, regex: re.Pattern[str], others: list[re.Pattern[str]]) -> _Hit | None:
    match = regex.search(row.text)
    if match is None:
        return None
    end = len(row.text)
    for other in others:  # stop at the next label on the same row ("Patient: X Collected: Y")
        later = other.search(row.text, match.end())
        if later is not None and later.start() < end:
            end = later.start()
    if not row.text[match.end() : end].strip():
        return None
    score = (2 if match.start() <= 2 else 0) + (1 if ":" in match.group() else 0)
    return _Hit(row, match.end(), end, score)


def _header(page: OcrPage) -> _Hit | None:
    """The first row with real words: the hospital, lab or doctor printed at the top."""
    for row in page.rows:
        if sum(ch.isalpha() for ch in row.text) >= 4:
            return _Hit(row, 0, len(row.text), 0)
    return None


def _words_between(row: OcrRow, start: int, end: int) -> tuple[OcrWord, ...]:
    words: list[OcrWord] = []
    position = 0
    for word in row.words:
        if position < end and position + len(word.text) > start:
            words.append(word)
        position += len(word.text) + 1
    return tuple(words)


def read_line_items(page: OcrPage) -> tuple[LineItem, ...]:
    """Rows between the 'Particulars' header and the total that end in an amount."""
    rows = page.rows
    start = next((i + 1 for i, row in enumerate(rows) if _ITEMS_HEADER.search(row.text)), 0)
    items: list[LineItem] = []
    for row in rows[start:]:
        if _ITEMS_END.search(row.text):
            break
        item = _line_item(row)
        if item is not None:
            items.append(item)
    return tuple(items)


def _line_item(row: OcrRow) -> LineItem | None:
    """A row ending in an amount. OCR sometimes splits one amount into pieces ('12, 000. 00');
    pieces are joined only when each but the last ends in ',' or '.', so a quantity before an
    amount ('x 2 1,200.00') is never glued onto it."""
    for size in (3, 2, 1):
        if len(row.words) <= size:
            continue
        parts = [word.text for word in row.words[-size:]]
        if any(not part.endswith((",", ".")) for part in parts[:-1]):
            continue
        amount = "".join(parts)
        if not _AMOUNT_TOKEN.match(amount):
            continue
        description = clean_text(" ".join(word.text for word in row.words[:-size]))
        if sum(ch.isalpha() for ch in description) < 3:
            return None
        confidence = sum(w.confidence for w in row.words) / len(row.words)
        return LineItem(description, amount, parse_amount(amount), Method.OCR, confidence, row.box)
    return None
