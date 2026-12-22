"""What the detectors look at: the claim's own pages, and its bills as the register knows them."""

from dataclasses import dataclass

from claims_core.bills import PresentedBill
from claims_core.contract import DocType
from claims_core.readings import PageReading
from claims_core.resolve import ClaimFacts


@dataclass(frozen=True)
class Case:
    facts: ClaimFacts
    pages: tuple[PageReading, ...]  # every page read, without the extra copies of a bill
    bills: tuple[PresentedBill, ...] = ()

    def of_type(self, *types: DocType) -> tuple[PageReading, ...]:
        return tuple(page for page in self.pages if page.doc_type in types)
