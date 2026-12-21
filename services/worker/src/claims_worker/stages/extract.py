"""Stage 5: read every page twice (vision model and OCR), merge, re-read pages that fail a check.

Without a model (the OCR-only configuration) the OCR reading is used alone. If the model is
unavailable after its fallbacks, the page keeps its OCR reading and says so, at lower confidence.
"""

from claims_core.checks import REREAD_ON, check_page
from claims_core.contract import DocType
from claims_core.merge import merge_readings
from claims_core.ocr_reader import read_page_with_ocr
from claims_core.ports import PageReader
from claims_core.readings import PageReading
from claims_infra.errors import LlmUnavailableError
from claims_worker.context import Page, StageContext, StageResult
from claims_worker.stages._pages import for_each_page


async def run(ctx: StageContext) -> StageResult:
    todo = [page for page in ctx.claim.pages if page.reading is None]
    reader, reread = ctx.deps.reader, ctx.deps.reread

    async def read(page: Page) -> None:
        await _read_page(page, reader, reread=reread)

    await for_each_page(todo, ctx.deps.concurrency, read)
    rereads = sum("reread" in page.read_by for page in todo)
    return StageResult("extract", f"{len(todo)} pages read, {rereads} re-read")


async def _read_page(page: Page, reader: PageReader | None, *, reread: bool) -> None:
    assert page.ocr is not None, "ocr runs before extract"
    assert page.doc_type is not None, "classify runs before extract"
    ocr_reading = read_page_with_ocr(page.ocr, page.doc_type, page.page_id)
    if reader is None or page.doc_type is DocType.OTHER:
        page.reading, page.read_by = ocr_reading, "ocr"
        return
    try:
        first = await reader.read(page.page_id, page.rendered.png, page.doc_type)
    except LlmUnavailableError as exc:
        page.reading, page.read_by = ocr_reading, "ocr"
        page.notes.append(f"model unavailable, OCR reading used: {exc.retryable=}")
        return
    page.reading, page.read_by = merge_readings(first, ocr_reading, page.ocr), "model+ocr"
    if reread and _needs_reread(page.reading):
        await _reread(page, reader, ocr_reading)


def _needs_reread(reading: PageReading) -> bool:
    return any(problem.code in REREAD_ON for problem in check_page(reading))


async def _reread(page: Page, reader: PageReader, ocr_reading: PageReading) -> None:
    """A stronger model reads the page again; its reading is kept if it fixes a problem."""
    assert page.ocr is not None
    assert page.doc_type is not None
    assert page.reading is not None
    try:
        second = await reader.read(page.page_id, page.rendered.png, page.doc_type, reread=True)
    except LlmUnavailableError:
        page.notes.append("re-read unavailable")
        return
    merged = merge_readings(second, ocr_reading, page.ocr)
    if len(check_page(merged)) < len(check_page(page.reading)):
        page.reading, page.read_by = merged, "model+ocr, reread"
    else:
        page.read_by = "model+ocr, reread confirmed"
