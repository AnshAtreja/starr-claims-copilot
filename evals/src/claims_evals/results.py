"""What one eval run produced, per configuration and per claim."""

from dataclasses import dataclass
from decimal import Decimal

from claims_evals.score import DecisionOutcome, FieldOutcome, FlagOutcome
from claims_infra.llm.gateway import LlmCall


@dataclass(frozen=True)
class Rejection:
    """A claim that a clause of the policy makes not payable."""

    decision: str  # reject, or query when the documents are in doubt too
    clauses: tuple[str, ...]
    otherwise: Decimal  # what would have been payable


@dataclass(frozen=True)
class ClaimOutcome:
    claim_id: str
    fields: list[FieldOutcome]  # empty for a claim the client did not label
    decision: DecisionOutcome | None  # None for a claim the client did not label
    flags: FlagOutcome
    calls: list[LlmCall]
    stage_ms: dict[str, int]
    error: str | None
    core: tuple[str, ...] = ()  # where the core system's record differs from the documents (--core)
    rejection: Rejection | None = None


@dataclass(frozen=True)
class ConfigResult:
    name: str
    claims: list[ClaimOutcome]

    @property
    def fields(self) -> list[FieldOutcome]:
        return [outcome for claim in self.claims for outcome in claim.fields]

    @property
    def decisions(self) -> list[DecisionOutcome]:
        return [claim.decision for claim in self.claims if claim.decision is not None]

    @property
    def flags(self) -> list[FlagOutcome]:
        return [claim.flags for claim in self.claims]

    @property
    def calls(self) -> list[LlmCall]:
        return [call for claim in self.claims for call in claim.calls]


OFFICER = "officer"  # no answer was verified, so a person decides
NOT_TRIED = "not tried"  # no model was asked


@dataclass(frozen=True)
class Tried:
    """A made-up case for a model task (wording.py), and the answer it got."""

    task: str
    wording: str
    expected: str
    answer: str  # after the citation check
    confidence: float | None  # the model's own; None when it gave no answer
    note: str  # why its answer was not used

    @property
    def score(self) -> str:
        if self.answer == NOT_TRIED:
            return NOT_TRIED
        if self.answer == self.expected:
            return "right"
        return "left to an officer" if self.answer == OFFICER else "wrong"
