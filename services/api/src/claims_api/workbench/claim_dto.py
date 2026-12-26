"""What the workbench API says about one claim. Money is sent as text, so it stays exact."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from claims_core.adjudication import FindingKind, Question
from claims_core.categories import LineCategory
from claims_core.contract import ClaimType, Decision, DocType, FraudFlag
from claims_core.review import Kind, ReasonCode
from claims_infra.db.claims_repo import NetworkFrom
from claims_infra.errors import FileProblem


class FromRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Box(BaseModel):
    """In pixels of the page image, from its top left corner."""

    x0: int
    y0: int
    x1: int
    y1: int


class Source(BaseModel):
    """Where a value is printed. Without a box the page is known, but not the place on it."""

    page_id: UUID
    box: Box | None


class PageLine(BaseModel):
    """One line of a page in Hindi: its words, and what a model says they are in English."""

    written: str
    english: str
    source: Source


class Page(BaseModel):
    id: UUID
    file: str
    number: int  # within its file, from 1
    doc_type: DocType | None
    width: int
    height: int
    copy_of: UUID | None  # the page this one repeats; a copy is not counted
    read_by: str | None
    notes: list[str]
    lines: list[PageLine]  # empty unless the page is in Hindi


class FieldCandidate(BaseModel):
    value: str
    doc_type: DocType
    confidence: float
    source: Source


class ClaimField(BaseModel):
    """One value for the claim, chosen among what its documents say."""

    name: str
    value: str | None
    written: str | None  # the words on the page, when they are in Hindi
    confidence: float
    needs_a_look: bool  # the reading is not sure enough to be taken without looking at the page
    reason: str
    source: Source | None
    candidates: list[FieldCandidate]


class Evidence(BaseModel):
    label: str
    value: str
    source: Source | None


class FlagRaised(BaseModel):
    code: FraudFlag
    reason: str
    evidence: list[Evidence]


class Citation(BaseModel):
    clause_id: str
    quote: str


class Step(BaseModel):
    """One rule at work on an amount."""

    rule_id: str
    clause_id: str | None
    note: str
    before: Decimal
    after: Decimal


class Line(BaseModel):
    position: int
    description: str
    written: str | None  # the words on the bill, when they are in Hindi
    needs_a_look: bool  # its words or its amount were hard to read
    category: LineCategory | None  # null: nobody could place it, so an officer decides
    item: str | None
    category_source: str
    citation: Citation | None
    note: str
    billed: Decimal | None  # null: the amount could not be read
    payable: Decimal
    steps: list[Step]
    source: Source | None


class DeductionView(FromRow):
    """What one rule took off the amount billed, over all lines."""

    rule_id: str
    clause_id: str | None
    amount: Decimal


class Finding(BaseModel):
    kind: FindingKind
    rule_id: str
    clause_id: str | None
    text: str


class ClauseAnswer(BaseModel):
    question: Question
    applies: bool | None  # null: not settled, so an officer decides
    item: str | None
    source: str
    citation: Citation | None
    note: str


class Member(BaseModel):
    plan: str | None
    sum_insured: Decimal | None
    age_at_admission: int | None
    first_policy_start: date | None
    sources: dict[str, str]
    notes: list[str]


class Adjudication(BaseModel):
    """How the rules worked out the amount."""

    id: UUID  # a decision names it, so that nobody decides on a draft they have not seen
    ruleset_version: str
    wording: str  # the policy document the clauses are from
    member: Member
    billed: Decimal
    payable: Decimal
    deductions: list[DeductionView]  # billed less these is payable
    lines: list[Line]
    steps: list[Step]  # on the claim as a whole, after its lines
    findings: list[Finding]
    answers: list[ClauseAnswer]
    clauses: dict[str, str]  # clause id -> its text


class DraftView(BaseModel):
    decision: Decision
    payable: Decimal
    reasons: list[str]


class RecordedDecision(BaseModel):
    """The decision that stands for the insurer's claim id."""

    id: UUID
    decision: Decision
    payable: Decimal
    kind: Kind
    reason: str
    reason_code: ReasonCode | None
    decided_by: str | None
    decided_at: datetime
    on_another_copy: bool  # made on an earlier or later submission of the same claim id
    core_reference: str | None  # null until the core has confirmed it
    given_up: bool  # the core did not take it, and it is not sent again by itself
    delivered_at: datetime | None


class BadFile(BaseModel):
    """The file that a claim could not be read for."""

    name: str
    problem: FileProblem


class ClaimDetail(BaseModel):
    id: UUID
    external_id: str
    policy_number: str
    claim_type: ClaimType | None  # null until the claim is processed
    network: bool | None  # null: nobody has said whether the hospital is in the network
    network_from: NetworkFrom | None  # who said so, when the claim did not come with it
    status: str
    progress: int
    stage: str | None
    bad_file: BadFile | None  # null for a claim that failed for another reason
    unanswered: bool  # the AI service or the core did not answer for it, so it can be read again
    received_at: datetime
    reviewer: str | None
    review_started_at: datetime | None
    pages: list[Page]
    fields: list[ClaimField]
    flags: list[FlagRaised]
    draft: DraftView | None  # null until the claim is processed
    adjudication: Adjudication | None  # null when no ruleset fits the claim's plan
    decision: RecordedDecision | None


class AuditEntry(FromRow):
    id: int
    at: datetime
    actor: str
    event_type: str
    payload: dict[str, object]
    hash: str
    intact: bool

    @field_validator("payload")
    @classmethod
    def _without_the_program_error(cls, payload: dict[str, object]) -> dict[str, object]:
        """That is for operators, who read it on the server (ADR-0019)."""
        return {key: value for key, value in payload.items() if key != "error"}


class History(BaseModel):
    entries: list[AuditEntry]  # the latest first
    has_earlier: bool
