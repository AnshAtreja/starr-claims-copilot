"""Vocabulary fixed by the client brief and the eval hook contract.

These values are part of an external contract: renaming one breaks the automated tests that
call the eval hook. Change them only together with the contract tests.
"""

from enum import StrEnum


class Decision(StrEnum):
    """Claim outcome, exactly as the brief defines it."""

    APPROVE = "approve"  # pay in full
    PARTIAL = "partial"  # pay less than billed
    REJECT = "reject"  # nothing payable
    QUERY = "query"  # send back to an officer (inconsistent or suspicious documents)


class FraudFlag(StrEnum):
    """Fraud and quality signals reported by the eval hook."""

    DUPLICATE_BILL = "duplicate_bill"
    IMPOSSIBLE_DATES = "impossible_dates"
    TOTAL_MISMATCH = "total_mismatch"
    NAME_AGE_MISMATCH = "name_age_mismatch"


class ClaimType(StrEnum):
    """What kind of claim it is, as the client's change request names them (CR-001)."""

    INPATIENT = "inpatient"
    DAYCARE = "daycare"  # a treatment finished in under 24 hours


class EvalStatus(StrEnum):
    """Processing status returned by the eval hook's status URL."""

    QUEUED = "queued"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class DocType(StrEnum):
    """Page classes used internally.

    The brief asks for bill, discharge, prescription, ID and other. Lab reports are kept as
    their own class because their dates help reconcile the stay; they are reported as "other".
    """

    BILL = "bill"
    DISCHARGE_SUMMARY = "discharge_summary"
    PRESCRIPTION = "prescription"
    ID_CARD = "id_card"
    LAB_REPORT = "lab_report"
    OTHER = "other"

    @property
    def brief_label(self) -> str:
        """The label this class carries in the brief's taxonomy."""
        return _BRIEF_LABELS[self]


_BRIEF_LABELS: dict[DocType, str] = {
    DocType.BILL: "bill",
    DocType.DISCHARGE_SUMMARY: "discharge",
    DocType.PRESCRIPTION: "prescription",
    DocType.ID_CARD: "id",
    DocType.LAB_REPORT: "other",
    DocType.OTHER: "other",
}

# Field names inside the eval hook's `result.fields` object, in the brief's order.
EVAL_RESULT_FIELDS: tuple[str, ...] = (
    "patient_name",
    "admission_date",
    "discharge_date",
    "diagnosis",
    "total_billed",
)
