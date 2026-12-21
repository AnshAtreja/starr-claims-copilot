"""Stage 3: Tesseract reads every page into words with boxes (runs locally, in parallel)."""

import asyncio

from claims_worker.context import Page, StageContext, StageResult
from claims_worker.stages._pages import for_each_page


async def run(ctx: StageContext) -> StageResult:
    todo = [page for page in ctx.claim.pages if page.ocr is None]

    async def read(page: Page) -> None:
        page.ocr = await asyncio.to_thread(ctx.deps.ocr.read, page.rendered.png)

    await for_each_page(todo, ctx.deps.concurrency, read)
    return StageResult("ocr", f"{len(todo)} pages read")
