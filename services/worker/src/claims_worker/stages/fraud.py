"""Stage 9: look for signs of fraud. It runs before the decision, because a signal sends the claim
to an officer (clause 7.4)."""

from claims_core.bills import bill_identities
from claims_core.fraud import detect
from claims_core.fraud.case import Case
from claims_core.signals import flags
from claims_worker.context import StageContext, StageResult


async def run(ctx: StageContext) -> StageResult:
    claim = ctx.claim
    assert claim.facts is not None, "resolve runs before fraud"
    bills = bill_identities(claim.facts, claim.policy_number)
    presented = await ctx.deps.bills.present(claim.claim_id, bills)
    pages = tuple(
        page.reading
        for page in claim.pages
        if page.reading is not None and page.page_id not in claim.facts.duplicates
    )
    claim.signals = detect(Case(claim.facts, pages, tuple(presented)))
    found = ", ".join(flag.value for flag in flags(claim.signals)) or "no signals"
    return StageResult("fraud", f"{len(bills)} bill(s) registered, {found}")
