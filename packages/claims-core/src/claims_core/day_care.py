"""The words "day care" on a discharge summary: one of the two signs of a day-care claim (CR-001).

Code decides whether they are there: it looks in what OCR read, where the words have a place on the
page, and in what the vision model copied, which it needs when OCR could not read a photo. The model
is asked for the words by name (`fields.DAY_CARE`), but its answer counts only if they are in it.
"""

import re
from dataclasses import replace

from claims_core.contract import DocType
from claims_core.fields import DAY_CARE
from claims_core.normalise import clean_text
from claims_core.ocr import OcrPage, union_all
from claims_core.readings import FieldReading, Method, PageReading

FIELD = DAY_CARE.name
# "day care", "Day-care", "daycare", across a line break too. Not "1 day. Care of the wound".
_WORDS = re.compile(r"\bday[\s_\-\u2010-\u2015]*care\b", re.IGNORECASE)


def with_day_care(reading: PageReading, page: OcrPage | None) -> PageReading:
    """The reading with the words as one of its fields, if it is a discharge summary with them."""
    if reading.doc_type is not DocType.DISCHARGE_SUMMARY:
        return reading
    found = (_read_by_ocr(page) if page else None) or _copied_by_model(reading)
    fields = {name: field for name, field in reading.fields.items() if name != FIELD}
    return replace(reading, fields={**fields, FIELD: found} if found else fields)


def _read_by_ocr(page: OcrPage) -> FieldReading | None:
    words = [word for row in page.rows for word in row.words]
    text = " ".join(word.text for word in words)
    match = _WORDS.search(text)
    if match is None:
        return None
    hit, start = [], 0
    for word in words:
        if start < match.end() and start + len(word.text) > match.start():
            hit.append(word)
        start += len(word.text) + 1
    said = clean_text(match.group())
    confidence = sum(word.confidence for word in hit) / len(hit)
    return FieldReading(FIELD, said, said, Method.OCR, confidence, union_all(w.box for w in hit))


def _copied_by_model(reading: PageReading) -> FieldReading | None:
    """In the field for them, or in another one: "Phacoemulsification with IOL (day care)"."""
    asked = reading.fields.get(FIELD)
    for field in (*((asked,) if asked else ()), *reading.fields.values()):
        if match := _WORDS.search(field.raw):
            said = clean_text(match.group())
            return replace(field, name=FIELD, raw=said, value=said, alternative=None)
    return None
