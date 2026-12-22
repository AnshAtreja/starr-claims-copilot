"""Reads a policy wording PDF into its clause index: clause id -> text.

Clauses are found in order (1.1, 1.2, 2.1, ...), so a reference inside a clause ("the limit in
4.1") is never mistaken for the start of clause 4.1. The rulesets carry a copy of this index;
a test checks the copy against the PDFs whenever the claims pack is present.
"""

import re
from pathlib import Path

import pypdfium2 as pdfium

from claims_infra.documents.render import PDFIUM_LOCK

_HEADING = re.compile(r"^\d+\.\s+[A-Z][A-Za-z ]+$")  # "5. Exclusions"


def wording_lines(pdf: Path) -> list[str]:
    """The wording's lines, whitespace collapsed; the first is its title."""
    with PDFIUM_LOCK:
        document = pdfium.PdfDocument(pdf)
        lines = [
            line for page in document for line in page.get_textpage().get_text_range().splitlines()
        ]
    return [" ".join(line.split()) for line in lines if line.strip()]


def clause_index(pdf: Path) -> dict[str, str]:
    body = " ".join(line for line in wording_lines(pdf)[1:] if not _HEADING.match(line))
    return split_clauses(body)


def split_clauses(body: str) -> dict[str, str]:
    """Split text at clause numbers, expecting each next number in turn (x.y+1 or x+1.1)."""
    found: dict[str, str] = {}
    start = _find("1.1", body, 0)
    if start is None:
        return found
    current, position = "1.1", start
    while True:
        major, minor = (int(part) for part in current.split("."))
        candidates = [
            (c, _find(c, body, position + 1)) for c in (f"{major}.{minor + 1}", f"{major + 1}.1")
        ]
        following = min(
            ((c, p) for c, p in candidates if p is not None), key=lambda x: x[1], default=None
        )
        end = following[1] if following else len(body)
        found[current] = " ".join(body[position + len(current) : end].split())
        if following is None:
            return found
        current, position = following


def _find(clause: str, body: str, start: int) -> int | None:
    match = re.compile(rf"(?<![\d.]){re.escape(clause)}\s").search(body, start)
    return match.start() if match else None
