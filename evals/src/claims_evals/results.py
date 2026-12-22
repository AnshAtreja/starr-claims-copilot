"""What one eval run produced, per configuration and per claim."""

from dataclasses import dataclass

from claims_evals.score import DecisionOutcome, FieldOutcome, FlagOutcome
from claims_infra.llm.gateway import LlmCall


@dataclass(frozen=True)
class ClaimOutcome:
    claim_id: str
    fields: list[FieldOutcome]  # empty for a claim the client did not label
    decision: DecisionOutcome | None  # None for a claim the client did not label
    flags: FlagOutcome
    calls: list[LlmCall]
    stage_ms: dict[str, int]
    error: str | None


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
