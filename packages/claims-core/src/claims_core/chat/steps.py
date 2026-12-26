"""What the copilot is doing while an officer waits for an answer (ADR-0021).

Every step is something that code did or saw. A model's own thoughts are not among them: nothing
could prove them, and an officer would read them like an answer.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from claims_core.chat.answer import Statement
from claims_core.chat.sources import Page, PassageKind, Source


class StepKind(StrEnum):
    OPENED = "opened"  # the pages, the policy and the working are at hand
    ASKED = "asked"  # a model has them, and the question
    NEXT_MODEL = "next_model"  # that one gave no answer, so another one has them
    FOUND = "found"  # words that prove a sentence: on a page, in a clause, or in the working
    LEFT_OUT = "left_out"  # a sentence that could not be proven


@dataclass(frozen=True)
class Step:
    kind: StepKind
    pages: int | None = None  # how many were opened
    page_id: str | None = None  # where the words were found; neither of the two: in the working
    clause_id: str | None = None


def found(statement: Statement) -> Iterable[Step]:
    """Where the words were that prove a sentence."""
    return (_found_in(quote.source) for quote in statement.quotes)


def _found_in(source: Source) -> Step:
    if isinstance(source, Page):
        return Step(StepKind.FOUND, page_id=source.page_id)
    clause = source.label if source.kind is PassageKind.CLAUSE else None
    return Step(StepKind.FOUND, clause_id=clause)
