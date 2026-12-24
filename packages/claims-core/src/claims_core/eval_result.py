"""The eval hook's status and result payloads (contract kept exactly; ARCHITECTURE section 10).
`claim_type` came with the client's change request (CR-001)."""

from collections.abc import Sequence
from decimal import Decimal

from claims_core.contract import (
    EVAL_RESULT_FIELDS,
    ClaimType,
    Decision,
    EvalStatus,
    FraudFlag,
)
from claims_core.resolve import ClaimFacts

# Claim lifecycle status -> what the eval hook reports (ARCHITECTURE section 4).
_STATUS = {
    "received": EvalStatus.QUEUED,
    "processing": EvalStatus.PROCESSING,
    "ready": EvalStatus.READY,
    "in_review": EvalStatus.READY,
    "decided": EvalStatus.READY,
    "synced": EvalStatus.READY,
    "sync_retrying": EvalStatus.READY,
    "failed": EvalStatus.FAILED,
}


def eval_status(status: str) -> EvalStatus:
    return _STATUS[status]


def json_number(value: Decimal) -> int | float:
    """Money leaves the system as a JSON number: whole rupees as integers. Floats exist only here,
    at the boundary; every calculation before it used Decimal."""
    return int(value) if value == value.to_integral_value() else float(value)


def eval_result(
    facts: ClaimFacts,
    *,
    decision: Decision,
    payable: Decimal,
    flags: Sequence[FraudFlag],
    claim_type: ClaimType,
) -> dict[str, object]:
    fields: dict[str, object] = {name: facts.value(name) for name in EVAL_RESULT_FIELDS}
    total = facts.value("total_billed")
    fields["total_billed"] = json_number(Decimal(total)) if total is not None else None
    return {
        "decision": decision.value,
        "payable_amount": json_number(payable),
        "fields": fields,
        "fraud_flags": [flag.value for flag in flags],
        "claim_type": claim_type.value,
    }
