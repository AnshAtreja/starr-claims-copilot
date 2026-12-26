"""Combine the vision model's reading of a page with the OCR reading (ADR-0007).

The model is the primary reader (it copes with photos and handwriting); OCR is an independent
second reading with exact boxes. Agreement makes a value trustworthy, disagreement keeps the
model's value but lowers its confidence and records what OCR saw, so an officer can compare.

Confidence levels are fixed and explainable rather than "model confidence", which vision models
do not report reliably:
- both readers agree: 0.95
- model only, and its text is found on the page (grounded): 0.80
- model only, not found on the page, or the readers disagree: 0.60
- OCR only: the OCR word confidence x 0.8
Below 0.70 an officer is asked to compare the value with the page.
"""

from dataclasses import replace

from claims_core.fields import FieldSpec, asked_of_model, same_value
from claims_core.normalise import similarity
from claims_core.ocr import Box, OcrPage, union_all
from claims_core.readings import FieldReading, LineItem, Method, PageReading

AGREED = 0.95
GROUNDED = 0.80
DOUBTFUL = 0.60
NEEDS_A_LOOK_BELOW = 0.70
OCR_ONLY_FACTOR = 0.8
GROUNDING_MIN_SCORE = 0.8  # text similarity needed to call a model value "found on the page"
BOX_MIN_SCORE = 0.5  # below this the best match is too weak to highlight


def merge_readings(model: PageReading, ocr: PageReading, page: OcrPage) -> PageReading:
    fields: dict[str, FieldReading] = {}
    for spec in asked_of_model(model.doc_type):
        merged = _merge_field(spec, model.fields.get(spec.name), ocr.fields.get(spec.name), page)
        if merged is not None:
            fields[spec.name] = merged
    items = _merge_items(model.line_items, ocr.line_items, page)
    return PageReading(model.page_id, model.doc_type, fields, items)


def _merge_field(
    spec: FieldSpec, model: FieldReading | None, ocr: FieldReading | None, page: OcrPage
) -> FieldReading | None:
    if model is None or model.value is None:
        if ocr is None:
            return model
        return replace(ocr, confidence=ocr.confidence * OCR_ONLY_FACTOR)
    if ocr is not None and ocr.value is not None and same_value(spec.kind, model.value, ocr.value):
        return replace(model, method=Method.AGREED, confidence=AGREED, box=ocr.box)
    box, score = ground(model.raw, page)
    return replace(
        model,
        confidence=GROUNDED if score >= GROUNDING_MIN_SCORE and ocr is None else DOUBTFUL,
        box=box if score >= BOX_MIN_SCORE else None,
        alternative=ocr.value if ocr is not None else None,
    )


def _merge_items(
    model: tuple[LineItem, ...], ocr: tuple[LineItem, ...], page: OcrPage
) -> tuple[LineItem, ...]:
    if not model:
        return tuple(replace(item, confidence=item.confidence * OCR_ONLY_FACTOR) for item in ocr)
    remaining = list(ocr)
    merged: list[LineItem] = []
    for item in model:
        match = max(
            remaining, key=lambda o: similarity(o.description, item.description), default=None
        )
        if match is not None and similarity(match.description, item.description) >= 0.8:
            remaining.remove(match)
            if match.amount == item.amount:
                merged.append(replace(item, method=Method.AGREED, confidence=AGREED, box=match.box))
            else:
                merged.append(
                    replace(item, confidence=DOUBTFUL, box=match.box, alternative=match.raw_amount)
                )
            continue
        box, score = ground(f"{item.description} {item.raw_amount}", page)
        grounded = score >= GROUNDING_MIN_SCORE
        merged.append(replace(item, confidence=GROUNDED if grounded else DOUBTFUL, box=box))
    return tuple(merged)


def ground(text: str, page: OcrPage) -> tuple[Box | None, float]:
    """Where a value appears on the page: the run of OCR words on one row most like the text."""
    size = len(text.split())
    best: tuple[Box | None, float] = (None, 0.0)
    for row in page.rows:
        words = row.words
        for start in range(len(words)):
            for end in range(start + 1, min(len(words), start + size + 1) + 1):
                score = similarity(" ".join(w.text for w in words[start:end]), text)
                if score > best[1]:
                    best = (union_all(w.box for w in words[start:end]), score)
    return best
