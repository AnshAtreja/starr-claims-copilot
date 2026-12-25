"""What the model for Hindi gives back for one page: a copy of its words, and their English."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from claims_core.hindi.script import fold
from claims_core.ocr import Box
from claims_core.readings import WrittenLine


@dataclass(frozen=True)
class Written:
    """Words as they stand on the page, and what a model says they are in English."""

    text: str
    english: str | None = None


@dataclass(frozen=True)
class Charge:
    what: Written
    amount: str  # as it stands on the page


@dataclass(frozen=True)
class HindiPage:
    fields: Mapping[str, Written] = field(default_factory=dict)
    charges: tuple[Charge, ...] = ()
    lines: tuple[WrittenLine, ...] = ()

    def place(self, *texts: str) -> Box | None:
        """The line of the page with these words. An amount can also stand on a line of its own."""
        wanted = [fold(text) for text in texts]
        having = [line for line in self.lines if wanted[0] and wanted[0] in fold(line.written)]
        whole = [line for line in having if all(text in fold(line.written) for text in wanted)]
        found = next(iter(whole or having), None)
        return found.box if found else None
