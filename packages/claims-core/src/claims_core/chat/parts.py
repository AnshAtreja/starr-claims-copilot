"""The parts of a question that an answer leaves open (ADR-0022).

A question can ask for two things, and a model may find only one of them. Then the officer has to be
told which one is missing. Nothing can prove that something is not in a claim, so this rests on the
model's word. But it may only point at the officer's own words, and code looks them up in the
question.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

_EDGES = ".,;:!?()[]\"'\u2018\u2019\u201c\u201d"


class Why(StrEnum):
    NOT_FOUND = "not_found"  # no source says it
    DECLINED = "declined"  # it asks for a decision, for advice or about something else


@dataclass(frozen=True)
class OpenPart:
    words: str  # the officer's own; empty when the model named words that are not in the question
    why: Why


def as_asked(parts: Iterable[OpenPart], question: str) -> tuple[OpenPart, ...]:
    """The parts in the words of the question. One that is the whole question says no more than the
    verdict does, so it is not among them."""
    asked = question.split()
    whole = _bare(asked)
    found = (OpenPart(_words_in(asked, part.words), part.why) for part in parts)
    return tuple(dict.fromkeys(part for part in found if _bare(part.words.split()) != whole))


def _words_in(asked: Sequence[str], words: str) -> str:
    wanted = _bare(words.split())
    for start in range(len(asked) - len(wanted) + 1 if wanted else 0):
        there = asked[start : start + len(wanted)]
        if _bare(there) == wanted:
            return " ".join(there).strip(_EDGES)
    return ""


def _bare(words: Sequence[str]) -> list[str]:
    return [word.strip(_EDGES).casefold() for word in words]
