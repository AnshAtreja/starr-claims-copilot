"""Request and response bodies of the eval hook. The contract is kept exactly (ARCHITECTURE.md
section 10). The brief shows the items of `files` only as "...", so they are read liberally:
a URL, a data: URI or bare base64 string, or an object with a URL or base64 content."""

from pydantic import AliasChoices, BaseModel, ConfigDict, Field

from claims_core.contract import ClaimType, Decision, EvalStatus, FraudFlag


class FileObject(BaseModel):
    model_config = ConfigDict(extra="ignore")

    url: str | None = None
    name: str | None = Field(
        default=None, validation_alias=AliasChoices("name", "filename", "file_name")
    )
    content: str | None = Field(
        default=None, validation_alias=AliasChoices("content", "content_base64", "data", "base64")
    )


class EvalClaimRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    claim_id: str = Field(min_length=1, max_length=64)
    policy_number: str = Field(min_length=1, max_length=64)
    files: list[str | FileObject] = Field(min_length=1)
    network: bool | None = None


class EvalClaimAccepted(BaseModel):
    status_url: str


class EvalFields(BaseModel):
    patient_name: str | None
    admission_date: str | None  # ISO 8601 date
    discharge_date: str | None
    diagnosis: str | None
    total_billed: int | float | None  # rupees


class EvalResult(BaseModel):
    decision: Decision
    payable_amount: int | float  # rupees
    fields: EvalFields
    fraud_flags: list[FraudFlag]
    # Added by the client's change request CR-001. A result stored before it has no type, and there
    # was only one then.
    claim_type: ClaimType = ClaimType.INPATIENT


class EvalClaimStatus(BaseModel):
    status: EvalStatus
    result: EvalResult | None  # set once the status is ready
