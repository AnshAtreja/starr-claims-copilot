"""The state one claim carries through the pipeline, and what each stage needs to do its work."""

from dataclasses import dataclass, field
from datetime import date

from claims_core.adjudication import Adjudication, ClaimInput
from claims_core.classify import Classification
from claims_core.contract import DocType
from claims_core.decision import Outcome
from claims_core.member import Member
from claims_core.ocr import OcrPage
from claims_core.policy import RuleBook
from claims_core.ports import (
    BillRegister,
    ClauseInterpreter,
    HindiReader,
    HospitalDirectory,
    LineCategoriser,
    OcrEngine,
    PageReader,
    PolicyDirectory,
)
from claims_core.readings import PageReading
from claims_core.resolve import ClaimFacts
from claims_core.signals import Signal
from claims_infra.db.claims_repo import NetworkFrom
from claims_infra.documents.render import RenderedPage


@dataclass(frozen=True)
class ClaimFile:
    name: str
    data: bytes


@dataclass
class Page:
    page_id: str  # "<file name>#<page number>", unique within the claim
    file_name: str
    rendered: RenderedPage
    ocr: OcrPage | None = None
    classification: Classification | None = None
    doc_type: DocType | None = None
    classified_by: str = ""  # "rules", "model", or "guess" when no model could look
    reading: PageReading | None = None
    read_by: str = ""  # "ocr", "model+ocr", "model+ocr, reread" or "model+ocr, hindi"
    notes: list[str] = field(default_factory=list)  # what is unsure, in the officer's words


@dataclass
class ClaimRun:
    claim_id: str  # the sender's claim id, by which officers and the bill register know the claim
    files: list[ClaimFile]
    policy_number: str | None = None  # as the request gave it; looks the member up in the core
    received_on: date | None = None  # chooses the rules when no document gives a date
    network: bool | None = None  # whether the hospital is in the network, once somebody has said
    network_from: NetworkFrom | None = None  # who, if it was not the request
    pages: list[Page] = field(default_factory=list)
    facts: ClaimFacts | None = None
    member: Member | None = None
    signals: tuple[Signal, ...] = ()
    claim_input: ClaimInput | None = None  # what the rules read; None when no ruleset applies
    adjudication: Adjudication | None = None
    outcome: Outcome | None = None
    model_calls: dict[str, int] = field(default_factory=dict)  # adjudication task -> calls
    stage_ms: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Deps:
    ocr: OcrEngine
    reader: PageReader | None  # None: OCR only, the free baseline configuration
    rulebook: RuleBook  # the plans' rulesets, wording table and Hindi words, loaded at start-up
    bills: BillRegister  # every bill claimed so far, to notice one that comes back
    hindi: HindiReader | None = None  # None: a page in Hindi is read once, and code translates it
    categoriser: LineCategoriser | None = None  # None: unplaced bill lines go to an officer
    interpreter: ClauseInterpreter | None = None  # None: clause questions go to an officer
    policies: PolicyDirectory | None = None  # None: the core system is not consulted (evals)
    hospitals: HospitalDirectory | None = None  # None: only the request says who is in the network
    concurrency: int = 4  # pages worked on at once inside a stage
    reread: bool = True  # send pages that fail a check to the reread_page route


@dataclass(frozen=True)
class StageContext:
    claim: ClaimRun
    deps: Deps


@dataclass(frozen=True)
class StageResult:
    stage: str
    detail: str = ""
