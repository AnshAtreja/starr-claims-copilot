"""Stage 8: the member's plan, sum insured, age and first policy start, from the core system's
record of the policy, else from the ID card.

A core that does not answer never stops a claim: the snapshot says what could not be verified."""

from dataclasses import replace

import structlog

from claims_core.inputs import member_documents, stay
from claims_core.member import Found, NoRecord, policy_problems, resolve_member
from claims_core.ports import PolicyDirectory
from claims_infra.errors import CoreError
from claims_worker.context import StageContext, StageResult

log = structlog.get_logger()


async def run(ctx: StageContext) -> StageResult:
    claim, deps = ctx.claim, ctx.deps
    assert claim.facts is not None, "resolve runs before member"
    found = await _look_up(claim.policy_number, deps.policies)
    documents = member_documents(claim.facts)
    claim.member = resolve_member(
        documents,
        found,
        plan_for=deps.rulebook.plan_for,
        admission=stay(claim.facts).admission,
    )
    problems = policy_problems(found, documents["patient_name"])
    claim.facts = replace(claim.facts, problems=(*claim.facts.problems, *problems))
    plan = claim.member.plan or "unknown"
    details = [f"plan {plan} from {claim.member.sources['plan']}"]
    details += [found.value] if isinstance(found, NoRecord) else []
    details += [problem.detail for problem in problems if problem.detail not in details]
    return StageResult("member", "; ".join(details))


async def _look_up(policy_number: str | None, core: PolicyDirectory | None) -> Found:
    if core is None or not policy_number:
        return NoRecord.NOT_ASKED
    try:
        record = await core.policy(policy_number)
    except CoreError as exc:
        log.warning("policy_lookup_failed", error_type=type(exc).__name__)
        return NoRecord.NO_ANSWER
    return record if record is not None else NoRecord.UNKNOWN_POLICY
