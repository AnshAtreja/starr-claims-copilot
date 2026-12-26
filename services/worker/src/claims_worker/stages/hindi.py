"""Stage 6: pages in Hindi, read by a second model and put into English (ADR-0017).

Which pages are in Hindi shows in what the first model copied from them. From here on they are pages
like any other: the stages that follow see English values. If no second model answers, code
translates what it knows of the first copy, and the officer reads so next to the amount.
"""

from collections.abc import Sequence

from claims_core.contract import DocType
from claims_core.hindi.page import (
    PATIENT,
    TOTAL,
    in_english,
    spelled_as_printed,
)
from claims_core.hindi.reading import HindiPage
from claims_core.hindi.script import is_hindi
from claims_core.merge import NEEDS_A_LOOK_BELOW
from claims_core.ports import HindiReader
from claims_core.readings import PageReading
from claims_core.unanswered import NO_ANSWER, NOT_SET_UP
from claims_infra.errors import LlmUnavailableError
from claims_worker.context import Page, StageContext, StageResult
from claims_worker.stages._pages import for_each_page

DONE = "hindi"  # in `read_by`, so that a retry does not read the page again
# The officer reads these behind the names of the pages that they are about.
READ_ONCE = "in Hindi, and read only once, because"
UNSURE = "in Hindi, and some lines or the total are not certain, so compare them with the page"


async def run(ctx: StageContext) -> StageResult:
    todo = [page for page in ctx.claim.pages if _is_waiting(page)]
    book = ctx.deps.rulebook

    async def read(page: Page) -> None:
        assert page.reading is not None
        again = await _read_again(page, ctx.deps.hindi)
        page.reading = in_english(page.reading, again, book.hindi, book.terms)
        page.read_by += f", {DONE}"
        if again is None:
            page.notes.append(f"{READ_ONCE} {NO_ANSWER if ctx.deps.hindi else NOT_SET_UP}")
        if _is_unsure_bill(page.reading):
            page.notes.append(UNSURE)

    await for_each_page(todo, ctx.deps.concurrency, read)
    printed = _printed_names(ctx.claim.pages)
    for page in todo:
        assert page.reading is not None
        page.reading = spelled_as_printed(page.reading, printed)
    return StageResult("hindi", f"{len(todo)} page(s) in Hindi, {book.hindi.version}")


def _is_waiting(page: Page) -> bool:
    return page.reading is not None and page.reading.in_hindi and DONE not in page.read_by


def _is_unsure_bill(page: PageReading) -> bool:
    total = page.fields.get(TOTAL)
    amounts = [line for line in page.line_items if line.written] + ([total] if total else [])
    return any(amount.confidence < NEEDS_A_LOOK_BELOW for amount in amounts)


async def _read_again(page: Page, reader: HindiReader | None) -> HindiPage | None:
    assert page.doc_type is not None
    if reader is None:
        return None
    try:
        return await reader.read(page.page_id, page.rendered.png, page.doc_type)
    except LlmUnavailableError:
        return None


def _printed_names(pages: Sequence[Page]) -> list[str]:
    """How the claim's other pages spell the patient, the ID card first."""
    readings = [page.reading for page in pages if page.reading is not None]
    readings.sort(key=lambda reading: reading.doc_type is not DocType.ID_CARD)
    found = [
        reading.fields[name] for reading in readings for name in PATIENT if name in reading.fields
    ]
    return [field.value for field in found if field.value and not is_hindi(field.raw)]
