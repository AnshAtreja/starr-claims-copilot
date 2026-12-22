"""Builds synthetic OCR pages, so reader tests need no images, no OCR engine and no claim data."""

from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from claims_core.ocr import Box, OcrPage, OcrWord
from claims_core.policy import RuleBook, Ruleset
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


# --- Adjudication: the real rulesets, read without claims_infra so these tests stay pure ---

RULESETS = Path(__file__).resolve().parents[3] / "rulesets"


@pytest.fixture(scope="session")
def book() -> RuleBook:
    files = sorted(RULESETS.glob("*.yaml"))
    wording = next(f for f in files if f.name.startswith("wording-"))
    terms = TermTable.model_validate(yaml.safe_load(wording.read_text()))
    plans = [f for f in files if f != wording]
    return RuleBook(
        tuple(Ruleset.model_validate(yaml.safe_load(f.read_text())) for f in plans), terms
    )
