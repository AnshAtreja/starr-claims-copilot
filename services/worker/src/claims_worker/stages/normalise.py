"""Stage 2: every claim file becomes upright page images at a fixed resolution."""

import asyncio

from claims_infra.documents.render import render_file
from claims_worker.context import Page, StageContext, StageResult


async def run(ctx: StageContext) -> StageResult:
    claim = ctx.claim
    if claim.pages:  # checkpoint: already rendered
        return StageResult("normalise", "skipped: pages exist")
    for claim_file in claim.files:
        rendered = await asyncio.to_thread(render_file, claim_file.data)
        for page in rendered:
            page_id = f"{claim_file.name}#{page.index + 1}"
            claim.pages.append(Page(page_id, claim_file.name, page))
    return StageResult("normalise", f"{len(claim.pages)} pages from {len(claim.files)} files")
