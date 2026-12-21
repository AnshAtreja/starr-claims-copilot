"""Stage 4: page type by keyword rules; a model looks only at pages the rules are unsure about."""

from claims_core.classify import classify_text
from claims_worker.context import Page, StageContext, StageResult
from claims_worker.stages._pages import for_each_page


async def run(ctx: StageContext) -> StageResult:
    reader = ctx.deps.reader
    todo = [page for page in ctx.claim.pages if page.doc_type is None]
    unsure: list[Page] = []
    for page in todo:
        assert page.ocr is not None, "ocr runs before classify"
        page.classification = classify_text(page.ocr.text)
        if page.classification.confident or reader is None:
            page.doc_type, page.classified_by = page.classification.doc_type, "rules"
        else:
            unsure.append(page)

    async def ask_model(page: Page) -> None:
        assert reader is not None
        page.doc_type = await reader.classify(page.page_id, page.rendered.png)
        page.classified_by = "model"

    await for_each_page(unsure, ctx.deps.concurrency, ask_model)
    return StageResult("classify", f"{len(todo) - len(unsure)} by rules, {len(unsure)} by model")
