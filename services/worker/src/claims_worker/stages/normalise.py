"""Stage 2: every claim file becomes upright page images at a fixed resolution."""

import asyncio

from claims_infra.documents.render import RenderedPage, render_file
from claims_infra.errors import about_file
from claims_worker.context import ClaimFile, Page, StageContext, StageResult


async def run(ctx: StageContext) -> StageResult:
    claim = ctx.claim
    if claim.pages:  # checkpoint: already rendered
        return StageResult("normalise", "skipped: pages exist")
    slots = asyncio.Semaphore(ctx.deps.concurrency)

    async def render(claim_file: ClaimFile) -> list[RenderedPage]:
        async with slots:
            with about_file(claim_file.name):
                return await asyncio.to_thread(render_file, claim_file.data)

    rendered = await asyncio.gather(*(render(claim_file) for claim_file in claim.files))
    for claim_file, pages in zip(claim.files, rendered, strict=True):
        for page in pages:
            page_id = f"{claim_file.name}#{page.index + 1}"
            claim.pages.append(Page(page_id, claim_file.name, page))
    return StageResult("normalise", f"{len(claim.pages)} pages from {len(claim.files)} files")
