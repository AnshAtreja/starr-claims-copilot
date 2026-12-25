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

    def clear(self, *types: DocType) -> tuple[PageReading, ...]:
        """Only the pages whose numbers can speak against somebody. On a page in Hindi that is hard
        to read, two models may have made the same mistake. An officer looks at those numbers."""
        return tuple(page for page in self.of_type(*types) if not page.hard_to_read)
