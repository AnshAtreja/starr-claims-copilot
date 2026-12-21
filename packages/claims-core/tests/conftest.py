"""Builds synthetic OCR pages, so reader tests need no images, no OCR engine and no claim data."""

from collections.abc import Callable

import pytest

from claims_core.ocr import Box, OcrPage, OcrWord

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
