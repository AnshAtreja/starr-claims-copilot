"""What one eval run produced, per configuration and per claim."""

from dataclasses import dataclass

from claims_evals.score import DecisionOutcome, FieldOutcome
from claims_infra.llm.gateway import LlmCall


@dataclass(frozen=True)
class ClaimOutcome:
    claim_id: str
    outcomes: list[FieldOutcome]
    decision: DecisionOutcome
    calls: list[LlmCall]
    stage_ms: dict[str, int]
    error: str | None


@dataclass(frozen=True)
class ConfigResult:
    name: str
    claims: list[ClaimOutcome]

    @property
    def outcomes(self) -> list[FieldOutcome]:
        return [o for claim in self.claims for o in claim.outcomes]

    @property
    def decisions(self) -> list[DecisionOutcome]:
        return [claim.decision for claim in self.claims]

    @property
    def calls(self) -> list[LlmCall]:
        return [c for claim in self.claims for c in claim.calls]
