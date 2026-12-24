"""The made-up claims that try a change request of the client, and what became of them."""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from claims_core.contract import ClaimType, Decision
from claims_core.decision import Outcome
from claims_evals.dataset import ROOT
from claims_evals.papers import Papers

LABELS = ROOT / "evals" / "labels" / "cr-001.yaml"


class Expected(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    claim_type: ClaimType
    decision: Decision
    payable: Decimal


class Case(Papers):
    tries: str
    plan: str
    network: bool | None  # as the test hook sends it; None: nobody has said
    expect: Expected
    worked_out: str


class ChangeRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    change_request: str
    adds: frozenset[str]  # the rulesets that came with it
    claims: tuple[Case, ...]


@dataclass(frozen=True)
class Tried:
    case: Case
    before: Outcome | None  # without the new rulesets; None: it was not run, or did not finish
    after: Outcome | None

    @property
    def right(self) -> bool:
        if self.after is None:
            return False
        got, want = self.after, self.case.expect
        return (got.claim_type, got.decision, got.payable) == (
            want.claim_type, want.decision, want.payable,
        )  # fmt: skip


def load_change(path: Path = LABELS) -> ChangeRequest:
    return ChangeRequest.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
