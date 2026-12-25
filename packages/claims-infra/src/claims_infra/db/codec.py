"""Domain objects to and from the JSON stored in Postgres (OCR words, resolved facts)."""

from collections.abc import Sequence
from typing import Any

from claims_core.ocr import Box, OcrPage, OcrWord
from claims_core.readings import WrittenLine
from claims_core.resolve import ClaimFacts


def box_to_list(box: Box | None) -> list[int] | None:
    return [box.x0, box.y0, box.x1, box.y1] if box is not None else None


def box_from_list(values: list[int] | None) -> Box | None:
    return Box(*values) if values else None


def lines_to_json(lines: Sequence[WrittenLine]) -> list[dict[str, Any]] | None:
    """The lines of a page in Hindi; None for any other page."""
    return [
        {"written": line.written, "english": line.english, "box": box_to_list(line.box)}
        for line in lines
    ] or None


def lines_from_json(data: list[dict[str, Any]] | None) -> tuple[WrittenLine, ...]:
    return tuple(
        WrittenLine(line["written"], line["english"], box_from_list(line["box"]))
        for line in data or ()
    )


def ocr_to_json(page: OcrPage) -> dict[str, Any]:
    words = [
        [w.text, round(w.confidence, 3), w.box.x0, w.box.y0, w.box.x1, w.box.y1, w.line]
        for w in page.words
    ]
    return {"width": page.width, "height": page.height, "engine": page.engine, "words": words}


def ocr_from_json(data: dict[str, Any]) -> OcrPage:
    words = tuple(
        OcrWord(text, float(confidence), Box(x0, y0, x1, y1), int(line))
        for text, confidence, x0, y0, x1, y1, line in data["words"]
    )
    return OcrPage(int(data["width"]), int(data["height"]), words, str(data["engine"]))


def facts_to_json(facts: ClaimFacts, page_ids: dict[str, str]) -> dict[str, Any]:
    """`page_ids` maps the pipeline's page keys ('scan_01.pdf#1') to database page ids."""

    def page(key: str | None) -> str | None:
        return page_ids.get(key, key) if key is not None else None

    fields = {
        name: {
            "value": field.value,
            "page_id": page(field.page_id),
            "source": field.source,
            "confidence": round(field.confidence, 3),
            "reason": field.reason,
            "candidates": [
                {
                    "value": c.value,
                    "page_id": page(c.page_id),
                    "source": c.source,
                    "doc_type": c.doc_type.value,
                    "confidence": round(c.confidence, 3),
                }
                for c in field.candidates
            ],
        }
        for name, field in facts.fields.items()
    }
    problems = [
        {"code": p.code.value, "page_id": page(p.page_id), "detail": p.detail}
        for p in facts.problems
    ]
    return {
        "fields": fields,
        "bills": [page(bill.page_id) for bill in facts.bills],
        "duplicates": {page(k): page(v) for k, v in facts.duplicates.items()},
        "problems": problems,
    }
