from claims_core.contract import (
    EVAL_RESULT_FIELDS,
    ClaimType,
    Decision,
    DocType,
    EvalStatus,
    FraudFlag,
)


def test_decision_values_match_the_brief() -> None:
    assert {d.value for d in Decision} == {"approve", "partial", "reject", "query"}


def test_fraud_flags_match_the_brief() -> None:
    assert {f.value for f in FraudFlag} == {
        "duplicate_bill",
        "impossible_dates",
        "total_mismatch",
        "name_age_mismatch",
    }


def test_claim_types_match_the_change_request() -> None:
    assert [t.value for t in ClaimType] == ["inpatient", "daycare"]


def test_eval_statuses_match_the_brief() -> None:
    assert [s.value for s in EvalStatus] == ["queued", "processing", "ready", "failed"]


def test_eval_result_fields_match_the_brief() -> None:
    assert EVAL_RESULT_FIELDS == (
        "patient_name",
        "admission_date",
        "discharge_date",
        "diagnosis",
        "total_billed",
    )


def test_every_doc_type_maps_to_a_brief_label() -> None:
    assert {t.brief_label for t in DocType} == {"bill", "discharge", "prescription", "id", "other"}
