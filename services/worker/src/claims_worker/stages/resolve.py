"""Stage 7: one value per claim field across the documents; duplicates set aside."""

from claims_core.resolve import resolve_claim
from claims_worker.context import StageContext, StageResult


async def run(ctx: StageContext) -> StageResult:
    readings = [page.reading for page in ctx.claim.pages if page.reading is not None]
    facts = resolve_claim(readings)
    ctx.claim.facts = facts
    detail = f"{len(facts.bills)} bill(s), {len(facts.duplicates)} duplicate page(s), "
    return StageResult("resolve", detail + f"{len(facts.problems)} problem(s)")
