"""The state one claim carries through the pipeline, and what each stage needs to do its work."""

from dataclasses import dataclass, field

from claims_core.classify import Classification
from claims_core.contract import DocType
from claims_core.ocr import OcrPage
from claims_core.ports import OcrEngine, PageReader
from claims_core.readings import PageReading
from claims_core.resolve import ClaimFacts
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
    classified_by: str = ""  # "rules" or "model"
    reading: PageReading | None = None
    read_by: str = ""  # "ocr", "model+ocr" or "model+ocr, reread"
    notes: list[str] = field(default_factory=list)


@dataclass
class ClaimRun:
    claim_id: str
    files: list[ClaimFile]
    pages: list[Page] = field(default_factory=list)
    facts: ClaimFacts | None = None
    stage_ms: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Deps:
    ocr: OcrEngine
    reader: PageReader | None  # None: OCR only, the free baseline configuration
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
