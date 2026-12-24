"""Ask the chat questions whose answers are known: python -m claims_evals.chat.

The claims in evals/labels/chat*.yaml are made up. Each is drawn as papers, read by OCR alone and
worked out by the worker's own stages. Then the chat's model is asked, through the prompt, the
gateway and the check of every quote that an officer's question goes through.
"""

import argparse
import asyncio
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from claims_core.chat.answer import Answer, prove
from claims_core.chat.sources import ClaimSources, gather
from claims_core.chat.working import DraftRecord, Fact, describe
from claims_core.member import PolicyRecord
from claims_core.ports import ClaimChat
from claims_evals.budget import SpendGuard
from claims_evals.chat_cases import LABELS, Claim, Question, load_claims
from claims_evals.configs import OCR_ONLY, CallCollector, build_deps, gateway_for
from claims_evals.dataset import ROOT, today
from claims_evals.report_chat import Asked, write_report
from claims_infra.chat.model import LlmClaimChat
from claims_infra.errors import CacheMissError, LlmUnavailableError
from claims_infra.settings import Settings
from claims_worker.context import ClaimRun, Deps
from claims_worker.pipeline import run_pipeline

REPORTS = ROOT / "evals" / "reports"


class MadeUpPolicies:
    """The core system's part: it knows the policies of these claims (a PolicyDirectory)."""

    def __init__(self, claims: Iterable[Claim]) -> None:
        self._records = {claim.policy_number: claim.record() for claim in claims}

    async def policy(self, policy_number: str) -> PolicyRecord | None:
        return self._records.get(policy_number)


@dataclass(frozen=True)
class Material:
    sources: ClaimSources
    pictures: dict[str, bytes]

    async def picture(self, page_id: str) -> bytes:
        return self.pictures[page_id]


async def work_out(claim: Claim, deps: Deps) -> Material:
    ruleset = deps.rulebook.ruleset(claim.plan, claim.admitted)
    assert ruleset is not None, "every claim has a plan and a date with rules"
    files = claim.files(ruleset.plan_names[0])
    run = ClaimRun(claim.id, files, claim.policy_number, network=claim.network)
    await run_pipeline(run, deps)
    pages = [(p.page_id, p.doc_type, p.ocr) for p in run.pages if p.doc_type and p.ocr]
    sources = gather(pages, ruleset.clauses, describe(_draft(run)))
    return Material(sources, {page.page_id: page.rendered.png for page in run.pages})


def _draft(run: ClaimRun) -> DraftRecord:
    assert run.outcome is not None
    assert run.facts is not None
    assert run.claim_input is not None
    return DraftRecord(
        run.outcome.decision, run.outcome.payable, run.outcome.reasons,
        tuple(Fact(f.name, f.value, f.reason) for f in run.facts.fields.values()),
        run.facts.problems, run.signals, run.claim_input.ruleset, run.member, run.adjudication,
    )  # fmt: skip


async def ask(question: Question, material: Material, chat: ClaimChat) -> tuple[Answer | None, str]:
    """What the officer would see, or why there is nothing to see."""
    earlier = question.exchanges()
    try:
        proposal = await chat.answer(question.ask, material.sources, material.picture, earlier)
    except CacheMissError:
        return None, "no recorded reply: run with --allow-spend"
    except LlmUnavailableError:
        return None, "no model replied"
    return prove(proposal, material.sources), ""


async def ask_all(
    claims: Sequence[Claim], deps: Deps, chat: ClaimChat, guard: SpendGuard,
    collector: CallCollector,
) -> list[Asked]:  # fmt: skip
    asked = []
    for claim in claims:
        material = await work_out(claim, deps)
        for question in claim.questions:
            if not guard.can_afford_next():
                note = "the spending cap was reached"
                asked.append(Asked(claim.id, question, None, note, ()))
                continue
            first_call = len(collector.calls)
            answer, note = await ask(question, material, chat)
            calls = collector.calls[first_call:]
            guard.add_claim(calls)
            asked.append(Asked(claim.id, question, answer, note, tuple(calls)))
    return asked


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sets = sorted(file.stem for file in LABELS.glob("chat*.yaml"))
    parser.add_argument("--questions", default="chat", choices=sets, help="a file of evals/labels")
    parser.add_argument("--config", default="default", help="default, or chat=<route>")
    parser.add_argument(
        "--allow-spend", action="store_true", help="call models for unrecorded replies"
    )
    parser.add_argument(
        "--max-spend-inr", type=Decimal, help="required with --allow-spend: the run's budget in ₹"
    )
    args = parser.parse_args(argv)
    if args.allow_spend and args.max_spend_inr is None:
        parser.error("--allow-spend needs --max-spend-inr: a paid run always has a budget")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = _arguments(argv)
    claims, settings, collector = load_claims(args.questions), Settings(), CallCollector()
    guard = SpendGuard(args.max_spend_inr / settings.usd_inr_rate if args.allow_spend else None)
    deps = build_deps(
        OCR_ONLY, settings, collector, allow_spend=False, policies=MadeUpPolicies(claims)
    )
    gateway = gateway_for(args.config, settings, collector, allow_spend=args.allow_spend)
    asked = asyncio.run(ask_all(claims, deps, LlmClaimChat(gateway), guard, collector))
    for one in asked:
        print(f"  {one.claim_id} {one.score:10s} {one.question.ask}")
    print(f"spent: ₹{guard.spent_usd * settings.usd_inr_rate:.2f}")
    rate = settings.usd_inr_rate
    path = write_report(asked, REPORTS, today(), args.questions, args.config, rate)
    print(f"report: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
