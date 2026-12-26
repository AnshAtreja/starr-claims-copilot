"""The pipeline end to end on generated images, with a scripted OCR engine and model reader."""

import asyncio
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from claims_core.contract import Decision, DocType, FraudFlag
from claims_core.ocr import Box, OcrPage, OcrWord
from claims_core.readings import PageReading, reading_from_text
from claims_core.unanswered import NO_ANSWER, NOT_SET_UP
from claims_infra.bills import InMemoryBillRegister
from claims_infra.errors import LlmUnavailableError
from claims_infra.rulesets import load_rulebook
from claims_worker.context import ClaimFile, ClaimRun, Deps
from claims_worker.pipeline import run_pipeline
from claims_worker.stages.adjudicate import NO_PLAN
from claims_worker.stages.extract import NO_REREAD, OCR_ALONE

BOOK = load_rulebook(Path(__file__).resolve().parents[3] / "rulesets")

SUMMARY = [
    "Apollo Lite Clinic",
    "DISCHARGE SUMMARY",
    "Name: Kiran Bhosale",
    "Date of admission: 2026-11-21",
    "Date of discharge: 2026-11-27",
    "Diagnosis: Dengue fever (A90)",
]
BILL = [
    "Apollo Lite Clinic",
    "FINAL BILL / INVOICE",
    "Bill No: APO/2026/31199",
    "Patient: Kiran Bhosale",
    "Particulars Amount (Rs)",
    "Room rent 108,000.00",
    "Diagnostics 4,800.90",
    "TOTAL 112,800.00",
]


def ocr_page(rows: list[str]) -> OcrPage:
    words = [
        OcrWord(token, 0.9, Box(100 + 150 * i, 100 + 60 * r, 240 + 150 * i, 130 + 60 * r), r)
        for r, row in enumerate(rows)
        for i, token in enumerate(row.split())
    ]
    return OcrPage(2000, 2000, tuple(words), "fake-ocr")


def blank(width: int) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (width, 400), "white").save(buffer, format="PNG")
    return buffer.getvalue()


class FakeOcr:
    """Answers by page width: each test file is a blank image of a different width."""

    def __init__(self, pages: dict[int, OcrPage]) -> None:
        self.pages = pages
        self.calls = 0

    @property
    def engine(self) -> str:
        return "fake-ocr"

    def read(self, image: bytes) -> OcrPage:
        self.calls += 1
        with Image.open(BytesIO(image)) as page:
            return self.pages[page.width]


class FakeReader:
    def __init__(
        self,
        first: dict[str, PageReading],
        second: dict[str, PageReading],
        kind: DocType | None = None,
    ) -> None:
        self.first, self.second, self.kind = first, second, kind
        self.reads: list[tuple[str, bool]] = []

    async def classify(self, page_id: str, image: bytes) -> DocType:
        if self.kind is None:
            raise LlmUnavailableError("scripted outage", retryable=True)
        return self.kind

    async def read(
        self, page_id: str, image: bytes, doc_type: DocType, *, reread: bool = False
    ) -> PageReading:
        self.reads.append((page_id, reread))
        source = self.second if reread else self.first
        if page_id not in source:
            raise LlmUnavailableError("scripted outage", retryable=True)
        return source[page_id]


def claim(claim_id: str = "CLM-T1") -> ClaimRun:
    files = [ClaimFile("summary.png", blank(600)), ClaimFile("bill.png", blank(640))]
    return ClaimRun(claim_id, files)


OCR = {600: ocr_page(SUMMARY), 640: ocr_page(BILL)}


def deps(reader: FakeReader | None = None, photo: tuple[str, ...] = ()) -> Deps:
    pages = OCR | {680: ocr_page(list(photo))}
    return Deps(FakeOcr(pages), reader, BOOK, InMemoryBillRegister())


def claim_with_a_photo() -> ClaimRun:
    run = claim()
    run.files.append(ClaimFile("photo.png", blank(680)))
    return run


def test_ocr_only_reads_every_field_and_times_every_stage() -> None:
    run = claim()
    asyncio.run(run_pipeline(run, deps()))
    assert run.facts is not None
    assert run.facts.value("patient_name") == "Kiran Bhosale"
    assert run.facts.value("diagnosis") == "Dengue fever"
    assert run.facts.value("total_billed") == "112800.90"  # OCR alone keeps its misread digit
    assert set(run.stage_ms) == {
        "normalise", "ocr", "classify", "extract", "hindi", "resolve", "member", "fraud",
        "adjudicate",
    }  # fmt: skip
    assert {page.read_by for page in run.pages} == {"ocr"}


def test_a_claim_without_an_id_card_ends_undecided_for_an_officer() -> None:
    run = claim()
    asyncio.run(run_pipeline(run, deps()))
    assert run.outcome is not None
    assert run.outcome.decision is Decision.QUERY
    mismatch = "Bill total does not match its line items (clause 7.4)"
    assert run.outcome.reasons == (NO_PLAN, mismatch)
    assert run.signals == ()  # OCR alone misread a digit: a query, never a fraud flag


def test_the_same_bill_under_a_second_claim_id_is_flagged_and_queried() -> None:
    first, second, shared = claim("CLM-T1"), claim("CLM-T2"), deps()
    for run in (first, second, first):  # the first claim processed again is still the first
        asyncio.run(run_pipeline(run, shared))
    assert first.signals == ()
    assert [signal.code for signal in second.signals] == [FraudFlag.DUPLICATE_BILL]
    assert second.outcome is not None
    assert second.outcome.decision is Decision.QUERY
    assert "Bill already presented with claim CLM-T1 (clause 7.4)" in second.outcome.reasons


def test_a_bill_that_does_not_add_up_is_reread_by_the_stronger_route() -> None:
    lines = (("Room rent", "1,08,000.00"), ("Diagnostics", "4,800.90"))
    fixed = (("Room rent", "1,08,000.00"), ("Diagnostics", "4,800.00"))
    total = {"printed_total": "1,12,800.00"}
    first = {
        "summary.png#1": reading_from_text("summary.png#1", DocType.DISCHARGE_SUMMARY, {}),
        "bill.png#1": reading_from_text("bill.png#1", DocType.BILL, total, lines),
    }
    second = {"bill.png#1": reading_from_text("bill.png#1", DocType.BILL, total, fixed)}
    reader = FakeReader(first, second)
    run = claim()
    asyncio.run(run_pipeline(run, deps(reader)))
    assert run.facts is not None
    assert run.facts.value("total_billed") == "112800.00"
    assert ("bill.png#1", True) in reader.reads
    assert run.pages[1].read_by == "model+ocr, reread"


def test_a_bill_that_no_model_can_read_again_stays_a_question_and_says_why() -> None:
    lines = (("Room rent", "1,08,000.00"), ("Diagnostics", "4,800.90"))
    first = {
        "summary.png#1": reading_from_text("summary.png#1", DocType.DISCHARGE_SUMMARY, {}),
        "bill.png#1": reading_from_text(
            "bill.png#1", DocType.BILL, {"printed_total": "1,12,800.00"}, lines
        ),
    }
    run = claim()
    asyncio.run(run_pipeline(run, deps(FakeReader(first, {}))))
    assert run.pages[1].notes == [NO_REREAD]
    assert run.outcome is not None
    assert run.outcome.decision is Decision.QUERY


def test_when_the_model_is_unavailable_the_page_keeps_its_ocr_reading() -> None:
    reader = FakeReader({}, {})
    run = claim()
    asyncio.run(run_pipeline(run, deps(reader)))
    assert run.facts is not None
    assert run.facts.value("patient_name") == "Kiran Bhosale"
    assert all(page.read_by == "ocr" and page.notes == [OCR_ALONE] for page in run.pages)


ONE_KNOWN_WORD = ("Dr. Meera Iyer", "Rx", "Paracetamol 650")  # too little for the rules
NO_KNOWN_WORD = ("Dr. Meera Iyer", "Rest for three days")


def test_a_model_sorts_the_page_that_the_rules_are_unsure_about() -> None:
    run, reader = claim_with_a_photo(), FakeReader({}, {}, kind=DocType.LAB_REPORT)
    asyncio.run(run_pipeline(run, deps(reader, ONE_KNOWN_WORD)))
    assert [page.classified_by for page in run.pages] == ["rules", "rules", "model"]
    assert run.pages[2].doc_type is DocType.LAB_REPORT


@pytest.mark.parametrize("reader", [FakeReader({}, {}), None], ids=["outage", "no model"])
@pytest.mark.parametrize(
    ("words", "guess", "note"),
    [
        (ONE_KNOWN_WORD, DocType.PRESCRIPTION, "filed under prescription as a guess, because {}"),
        (NO_KNOWN_WORD, DocType.OTHER, "not recognised, because {}, and not counted"),
    ],
)
def test_a_page_no_model_can_sort_is_a_guess_and_does_not_stop_the_claim(
    reader: FakeReader | None, words: tuple[str, ...], guess: DocType, note: str
) -> None:
    run = claim_with_a_photo()
    asyncio.run(run_pipeline(run, deps(reader, words)))
    page = run.pages[2]
    assert (page.doc_type, page.classified_by) == (guess, "guess")
    assert page.notes[0] == note.format(NO_ANSWER if reader else NOT_SET_UP)
    assert run.outcome is not None
    assert run.facts is not None
    assert run.facts.value("patient_name") == "Kiran Bhosale"


def test_running_again_resumes_instead_of_repeating_work() -> None:
    ocr = FakeOcr(OCR)
    run, same = claim(), Deps(ocr, None, BOOK, InMemoryBillRegister())
    asyncio.run(run_pipeline(run, same))
    asyncio.run(run_pipeline(run, same))
    assert ocr.calls == 2  # one per page, from the first run only


def test_the_words_day_care_are_found_on_a_page_that_was_read_before_we_looked_for_them() -> None:
    """A claim that was half done when the rule for day-care claims came (CR-001)."""
    pages = OCR | {600: ocr_page([*SUMMARY, "Admitted as a day-care patient"])}
    run = claim()
    asyncio.run(run_pipeline(run, Deps(FakeOcr(pages), None, BOOK, InMemoryBillRegister())))
    summary = run.pages[0]
    assert summary.reading is not None
    assert run.facts is not None
    assert run.facts.value("day_care") == "day-care"
    before = {name: field for name, field in summary.reading.fields.items() if name != "day_care"}
    summary.reading = replace(summary.reading, fields=before)
    asyncio.run(run_pipeline(run, Deps(FakeOcr({}), None, BOOK, InMemoryBillRegister())))
    assert run.facts.value("day_care") == "day-care"  # and no page was read again
