"""Try a change request of the client on made-up claims: python -m claims_evals.change_request.

No claim of the pack is from 2027 and none is a same-day stay, so `make eval` says only that CR-001
leaves older claims alone. The claims in evals/labels/cr-001.yaml say whether it does what was
asked. Each is drawn as papers and goes through the worker's own stages twice: without the rulesets
that the change added, and with them. OCR alone reads the papers unless --config names a model.
"""

import argparse
import asyncio
import sys
from collections.abc import Collection, Sequence
from dataclasses import replace
from decimal import Decimal

from claims_core.decision import Outcome
from claims_core.policy import RuleBook
from claims_evals.budget import SpendGuard
from claims_evals.change_cases import Case, ChangeRequest, Tried, load_change
from claims_evals.configs import OCR_ONLY, CallCollector, build_deps
from claims_evals.dataset import ROOT, today
from claims_evals.papers import draw_claim
from claims_evals.report_change import write_report
from claims_infra.bills import InMemoryBillRegister
from claims_infra.errors import LlmError
from claims_infra.settings import Settings
from claims_worker.context import ClaimRun, Deps
from claims_worker.pipeline import run_pipeline

REPORTS = ROOT / "evals" / "reports"


def without(book: RuleBook, versions: Collection[str]) -> RuleBook:
    return replace(book, rulesets=tuple(r for r in book.rulesets if r.version not in versions))


async def run_case(case: Case, deps: Deps) -> Outcome | None:
    ruleset = deps.rulebook.ruleset(case.plan, case.admitted)
    assert ruleset is not None, "every case has a plan and a date with rules"
    files = draw_claim(case, ruleset.plan_names[0])
    run = ClaimRun(case.id, files, case.policy_number, network=case.network)
    try:
        await run_pipeline(run, deps)
    except LlmError as exc:
        print(f"  {case.id}: {type(exc).__name__}: {exc}")
        return None
    return run.outcome


async def run_cases(
    change: ChangeRequest, deps: Deps, guard: SpendGuard, collector: CallCollector
) -> list[Tried]:
    """A model reads a page once at most: the second run finds the recorded reply."""
    old = replace(deps, bills=InMemoryBillRegister(), rulebook=without(deps.rulebook, change.adds))
    tried = []
    for case in change.claims:
        if not guard.can_afford_next():
            tried.append(Tried(case, None, None))
            continue
        first_call = len(collector.calls)
        tried.append(Tried(case, await run_case(case, old), await run_case(case, deps)))
        guard.add_claim(collector.calls[first_call:])
    return tried


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--config", default=OCR_ONLY, help="ocr-only, or default for the models")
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
    change, settings, collector = load_change(), Settings(), CallCollector()
    guard = SpendGuard(args.max_spend_inr / settings.usd_inr_rate if args.allow_spend else None)
    deps = build_deps(args.config, settings, collector, allow_spend=args.allow_spend)
    tried = asyncio.run(run_cases(change, deps, guard, collector))
    for one in tried:
        got = f"{one.after.decision} {one.after.payable}" if one.after else "no answer"
        print(f"  {one.case.id:8s} {'right' if one.right else 'WRONG'}: {got}")
    print(f"spent: ₹{guard.spent_usd * settings.usd_inr_rate:.2f}")
    path = write_report(change, tried, REPORTS, today(), args.config)
    print(f"report: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
