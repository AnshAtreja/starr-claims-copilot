"""Interfaces the core needs from the outside world; claims_infra provides the adapters."""

from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol

from claims_core.adjudication import BillLine, Question, Treatment
from claims_core.bills import BillIdentity, PresentedBill
from claims_core.chat.answer import Exchange, Proposal, ProposedStatement
from claims_core.chat.sources import ClaimSources
from claims_core.citations import AnswerProposal, LineProposal
from claims_core.contract import DocType
from claims_core.hindi.reading import HindiPage
from claims_core.member import PolicyRecord
from claims_core.ocr import OcrPage
from claims_core.policy import Ruleset
from claims_core.readings import PageReading
from claims_core.submission import CoreClaim, Receipt, Submission


class OcrEngine(Protocol):
    @property
    def engine(self) -> str: ...

    def read(self, image: bytes) -> OcrPage: ...


class PageReader(Protocol):
    """A vision model that reads page images. It copies text; code interprets it."""

    async def classify(self, page_id: str, image: bytes) -> DocType: ...

    async def read(
        self, page_id: str, image: bytes, doc_type: DocType, *, reread: bool = False
    ) -> PageReading: ...


class HindiReader(Protocol):
    """A second vision model, for a page in Hindi. It copies the page and says what the words are in
    English; claims_core.hindi checks both before anything rests on them."""

    async def read(self, page_id: str, image: bytes, doc_type: DocType) -> HindiPage: ...


class LineCategoriser(Protocol):
    """A model that places bill lines the wording table does not know. It proposes a category
    with a quoted clause; claims_core.citations checks the quote before any amount changes.
    Returns one proposal per line, in the lines' order: None where it has none."""

    async def categorise(
        self, lines: Sequence[BillLine], ruleset: Ruleset
    ) -> Sequence[LineProposal | None]: ...


class ClauseInterpreter(Protocol):
    """A model that answers one clause question about the treatment, quoting the clause."""

    async def interpret(
        self, question: Question, treatment: Treatment, ruleset: Ruleset
    ) -> AnswerProposal: ...


class AnswerListener(Protocol):
    """Hears an answer while a model writes it. The whole answer comes at the end all the same."""

    async def begins(self) -> None:
        """A model starts to answer. What another one had proposed before counts no more."""
        ...

    async def proposes(self, statement: ProposedStatement) -> None:
        """The model has finished this statement. Nobody has checked it yet."""
        ...


class ClaimChat(Protocol):
    """A model that answers an officer's question about one claim and quotes its sources. It
    proposes; claims_core.chat.answer keeps only what can be proven."""

    async def answer(
        self,
        question: str,
        sources: ClaimSources,
        picture: Callable[[str], Awaitable[bytes]],  # of a page, by its id
        earlier: Sequence[Exchange] = (),
        listener: AnswerListener | None = None,
    ) -> Proposal: ...


class PolicyDirectory(Protocol):
    """The insurer's system of record for policies: the core system (its SOAP GetPolicy)."""

    async def policy(self, policy_number: str) -> PolicyRecord | None:
        """None when the core has no such policy."""
        ...


class HospitalDirectory(Protocol):
    """Which hospitals are in the insurer's network."""

    async def in_network(self, hospital: str) -> bool | None:
        """None when nobody has said."""
        ...


class DecisionLedger(Protocol):
    """The insurer's system of record for claim decisions: the core system again."""

    async def submit(self, submission: Submission) -> Receipt:
        """Safe to repeat: the same request id returns the first receipt."""
        ...

    async def claim(self, claim_id: str) -> CoreClaim | None:
        """None when the core has no decision for the claim."""
        ...


class BillRegister(Protocol):
    """Every hospital bill claimed so far, so the same bill in a second claim is noticed."""

    async def present(
        self, claim_id: str, bills: Sequence[BillIdentity]
    ) -> Sequence[PresentedBill]:
        """Records the claim's bills and returns each with the bills other claims presented
        before it that may be the same. Safe to repeat: a bill keeps its first place, and a new
        reading of it replaces the old one."""
        ...
