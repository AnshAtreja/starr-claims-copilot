"""What the insurer's core system is told about a claim, and what it answers.

Only a person's decision is sent. Its request id is the decision's own id, so sending it again is
the same submission to the core, and a later decision on the same claim is a new one.
"""

from dataclasses import dataclass
from decimal import Decimal

from claims_core.contract import Decision


@dataclass(frozen=True)
class Submission:
    claim_id: str  # the insurer's claim id
    decision: Decision
    payable: Decimal
    remarks: str
    request_id: str


@dataclass(frozen=True)
class Receipt:
    """The core's answer to a submission: it has the decision."""

    reference: str
    status: str


@dataclass(frozen=True)
class CoreClaim:
    """The latest decision the core holds for a claim."""

    reference: str
    status: str
    payable: Decimal | None
