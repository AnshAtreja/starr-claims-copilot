from decimal import Decimal

import pytest

from claims_core.contract import (
    EVAL_RESULT_FIELDS,
    ClaimType,
    Decision,
    EvalStatus,
    FraudFlag,
)
from claims_core.eval_result import eval_result, eval_status, json_number
from claims_core.resolve import ClaimFacts, ResolvedField


def facts(**values: str | None) -> ClaimFacts:
    fields = {
        name: ResolvedField(name, value, "p#1", 0.9, "test") for name, value in values.items()
    }
    return ClaimFacts(fields, bills=())


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("received", EvalStatus.QUEUED),
        ("processing", EvalStatus.PROCESSING),
        ("ready", EvalStatus.READY),
        ("in_review", EvalStatus.READY),
        ("decided", EvalStatus.READY),
        ("synced", EvalStatus.READY),
        ("sync_retrying", EvalStatus.READY),
        ("failed", EvalStatus.FAILED),
    ],
)
def test_every_claim_status_maps_to_a_hook_status(status: str, expected: EvalStatus) -> None:
    assert eval_status(status) is expected


def test_whole_rupees_leave_as_integers_and_paise_as_decimals() -> None:
    assert json_number(Decimal("83767.00")) == 83767
    assert isinstance(json_number(Decimal("83767.00")), int)
    assert json_number(Decimal("139300.90")) == pytest.approx(139300.9)


def test_result_has_exactly_the_contract_shape() -> None:
    result = eval_result(
        facts(patient_name="Ravi Kumar", admission_date="2026-11-10", discharge_date="2026-11-12",
              diagnosis="Acute gastroenteritis", total_billed="5500.00", icd10="A09"),
        decision=Decision.PARTIAL,
        payable=Decimal("4200"),
        flags=[FraudFlag.TOTAL_MISMATCH],
        claim_type=ClaimType.DAYCARE,
    )  # fmt: skip
    assert set(result) == {"decision", "payable_amount", "fields", "fraud_flags", "claim_type"}
    assert tuple(result["fields"]) == EVAL_RESULT_FIELDS  # type: ignore[arg-type]
    assert result["decision"] == "partial"
    assert result["payable_amount"] == 4200
    assert result["fraud_flags"] == ["total_mismatch"]
    assert result["claim_type"] == "daycare"
    assert result["fields"] == {
        "patient_name": "Ravi Kumar",
        "admission_date": "2026-11-10",
        "discharge_date": "2026-11-12",
        "diagnosis": "Acute gastroenteritis",
        "total_billed": 5500,
    }


def test_missing_fields_are_null_not_absent() -> None:
    result = eval_result(facts(), decision=Decision.QUERY, payable=Decimal(0), flags=(),
                         claim_type=ClaimType.INPATIENT)  # fmt: skip
    assert result["fields"] == dict.fromkeys(EVAL_RESULT_FIELDS)
