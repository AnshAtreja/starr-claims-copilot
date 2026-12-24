"""What the chat may answer from: the pages of one claim, the policy's clauses, and the working.

Every source has a label. The model names it with each quote, and code looks the words up there.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from claims_core.contract import DocType
from claims_core.ocr import OcrPage

MOST_PAGES = 40  # of a claim that can be asked about: every question sends all of them

_CALLED = re.compile(r"^(clause|source)\s+")
_CLAUSE_NAMED = re.compile(r"\bclause ([\w.-]*\w)", re.IGNORECASE)


@dataclass(frozen=True)
class Page:
    """The model sees the picture of it. `ocr` is what the second reader saw (ADR-0007)."""

    label: str  # P1, P2, ...
    page_id: str
    doc_type: DocType
    ocr: OcrPage


class PassageKind(StrEnum):
    CLAUSE = "clause"
    WORKING = "working"


@dataclass(frozen=True)
class Passage:
    """Text of our own: a clause of the policy, or one step of how the draft came about."""

    label: str  # the clause's id; W1, W2, ... for the working
    kind: PassageKind
    text: str


type Source = Page | Passage


@dataclass(frozen=True)
class ClaimSources:
    pages: tuple[Page, ...]
    clauses: tuple[Passage, ...]
    working: tuple[Passage, ...]

    def find(self, label: str) -> Source | None:
        """By its label, also when a model writes "Clause 4.1" or "p2"."""
        wanted = _CALLED.sub("", label.strip().casefold())
        every: tuple[Source, ...] = (*self.pages, *self.clauses, *self.working)
        return next((source for source in every if source.label.casefold() == wanted), None)

    def clauses_named(self, text: str) -> tuple[Passage, ...]:
        """The clauses that the working names, in the policy's order."""
        named = set(_CLAUSE_NAMED.findall(text))
        return tuple(clause for clause in self.clauses if clause.label in named)


def gather(
    pages: Iterable[tuple[str, DocType, OcrPage]],  # page id, kind of page, what OCR read
    clauses: Mapping[str, str],
    working: Iterable[str],
) -> ClaimSources:
    return ClaimSources(
        tuple(Page(f"P{n}", *page) for n, page in enumerate(pages, start=1)),
        tuple(Passage(clause, PassageKind.CLAUSE, text) for clause, text in clauses.items()),
        tuple(
            Passage(f"W{n}", PassageKind.WORKING, text) for n, text in enumerate(working, start=1)
        ),
    )
