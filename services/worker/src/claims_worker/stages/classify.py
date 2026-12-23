"""Stage 4: page type by keyword rules; a model looks only at pages the rules are unsure about.

If no model answers, the claim goes on with the rules' best guess. The page says so in a note that
the officer reads next to the amount, because a bill taken for something else would be missing
from it.
"""

from collections import Counter

from claims_core.classify import classify_text
from claims_core.contract import DocType
from claims_core.ports import PageReader
from claims_core.resolve import DOC_NAMES
from claims_infra.errors import LlmUnavailableError
from claims_worker.context import Page, StageContext, StageResult
from claims_worker.stages._pages import for_each_page


async def run(ctx: StageContext) -> StageResult:
    reader = ctx.deps.reader
    todo = [page for page in ctx.claim.pages if page.doc_type is None]
    unsure: list[Page] = []
    for page in todo:
        assert page.ocr is not None, "ocr runs before classify"
        page.classification = classify_text(page.ocr.text)
        if page.classification.confident:
            page.doc_type, page.classified_by = page.classification.doc_type, "rules"
        else:
            unsure.append(page)

    async def settle(page: Page) -> None:
        await _settle(page, reader)

    await for_each_page(unsure, ctx.deps.concurrency, settle)
    by = Counter(page.classified_by for page in todo)
    detail = f"{by['rules']} by rules, {by['model']} by model, {by['guess']} guessed"
    return StageResult("classify", detail)


async def _settle(page: Page, reader: PageReader | None) -> None:
    """The type of a page the rules are unsure about: a model's answer, or else their guess."""
    assert page.classification is not None
    answer = await _ask(page, reader)
    if answer is not None:
        page.doc_type, page.classified_by = answer, "model"
        return
    page.doc_type, page.classified_by = page.classification.doc_type, "guess"
    page.notes.append(_note(page, page.doc_type))


async def _ask(page: Page, reader: PageReader | None) -> DocType | None:
    if reader is None:
        return None
    try:
        return await reader.classify(page.page_id, page.rendered.png)
    except LlmUnavailableError:
        return None


def _note(page: Page, guess: DocType) -> str:
    which = f"page {page.rendered.index + 1} of {page.file_name}"
    why = "because no model could look at it"
    if guess is DocType.OTHER:
        return f"{which} could not be recognised and is not counted, {why}"
    return f"{which} is filed under {DOC_NAMES[guess]} as a guess, {why}"
