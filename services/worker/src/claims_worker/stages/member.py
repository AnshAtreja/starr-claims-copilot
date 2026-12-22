"""Stage 8: the member's plan, sum insured and age: the core system's record, else the ID card."""

from claims_core.inputs import member_documents, stay
from claims_core.member import resolve_member
from claims_worker.context import StageContext, StageResult


async def run(ctx: StageContext) -> StageResult:
    claim, deps = ctx.claim, ctx.deps
    assert claim.facts is not None, "resolve runs before member"
    record = None
    if deps.policies is not None and claim.policy_number:
        record = await deps.policies.policy(claim.policy_number)
    claim.member = resolve_member(
        member_documents(claim.facts),
        record,
        plan_for=deps.rulebook.plan_for,
        admission=stay(claim.facts).admission,
    )
    plan = claim.member.plan or "unknown"
    return StageResult("member", f"plan {plan} from {claim.member.sources.get('plan', 'nowhere')}")
