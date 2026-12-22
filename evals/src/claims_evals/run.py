"""Run the evals: python -m claims_evals.run [options] (see --help).

Runs the worker's own pipeline stages in memory on the gold claims, once per configuration,
scores the five fields of the brief and the decision, payable, clauses and reason, and writes a
report to evals/reports/.
"""

import argparse
import asyncio
import sys
from decimal import Decimal
from pathlib import Path

from claims_core.contract import EVAL_RESULT_FIELDS
from claims_core.decision import Outcome
from claims_evals.budget import SpendGuard
from claims_evals.configs import CallCollector, build_deps
from claims_evals.dataset import ROOT, GoldClaim, load_gold, today, verify_pack
from claims_evals.report import write_report
from claims_evals.results import ClaimOutcome, ConfigResult
from claims_evals.score import DecisionOutcome, score_claim
from claims_infra.errors import CacheMissError, LlmError
from claims_infra.settings import Settings
from claims_worker.context import ClaimFile, ClaimRun, Deps
from claims_worker.pipeline import run_pipeline

REPORTS = ROOT / "evals" / "reports"


async def run_claim(claim: GoldClaim, deps: Deps, collector: CallCollector) -> ClaimOutcome:
    first_call = len(collector.calls)
    files = [ClaimFile(p.name, p.read_bytes()) for p in claim.files]
    run = ClaimRun(claim.claim_id, files, claim.policy_number)
    error = None
    try:
        await run_pipeline(run, deps)
    except CacheMissError:
        error = "model replies not recorded for this configuration (run with --allow-spend)"
    except LlmError as exc:
        error = f"model error: {type(exc).__name__}"
    predicted = {name: run.facts.value(name) if run.facts else None for name in EVAL_RESULT_FIELDS}
    outcomes = score_claim(claim.claim_id, predicted, claim.fields)
    decision = score_decision(claim, run.outcome if error is None else None)
    calls = collector.calls[first_call:]
    return ClaimOutcome(claim.claim_id, outcomes, decision, calls, dict(run.stage_ms), error)


def score_decision(claim: GoldClaim, outcome: Outcome | None) -> DecisionOutcome:
    return DecisionOutcome(
        claim_id=claim.claim_id,
        decision=outcome.decision.value if outcome else None,
        payable=outcome.payable if outcome else None,
        clauses=outcome.clauses if outcome else (),
        reason="; ".join(outcome.reasons) if outcome else "",
        expected_decision=claim.decision,
        expected_payable=Decimal(claim.payable_amount),
        expected_clauses=claim.policy_clauses,
        expected_reason=claim.reason,
    )


async def run_config(
    config: str, claims: list[GoldClaim], settings: Settings, guard: SpendGuard, allow_spend: bool
) -> tuple[ConfigResult, bool]:
    """The results, and whether the spending cap stopped the run before every claim was done."""
    collector = CallCollector()
    deps = build_deps(config, settings, collector, allow_spend=allow_spend)
    outcomes: list[ClaimOutcome] = []
    for claim in claims:  # one claim at a time, so each claim's model calls are its own
        if not guard.can_afford_next():
            print(f"  {config:28s} stopped before {claim.claim_id}: spending cap reached")
            return ConfigResult(config, outcomes), True
        outcome = await run_claim(claim, deps, collector)
        guard.add_claim(outcome.calls)
        status = outcome.error or f"{sum(o.status == 'correct' for o in outcome.outcomes)}/5 fields"
        print(f"  {config:28s} {claim.claim_id}: {status}", flush=True)
        outcomes.append(outcome)
    return ConfigResult(config, outcomes), False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", action="append", help="repeatable; default: ocr-only and default"
    )
    parser.add_argument("--claims", help="comma-separated claim ids (default: all 20 gold claims)")
    parser.add_argument(
        "--allow-spend", action="store_true", help="call models for unrecorded replies"
    )
    parser.add_argument(
        "--max-spend-inr", type=Decimal, help="required with --allow-spend: the run's budget in ₹"
    )
    parser.add_argument("--out", type=Path, default=REPORTS)
    args = parser.parse_args(argv)
    if args.allow_spend and args.max_spend_inr is None:
        parser.error("--allow-spend needs --max-spend-inr: a paid run always has a budget")
    problems = verify_pack()
    if problems:
        print(
            "claims pack does not match data/manifest.sha256 (run make data):",
            *problems[:10],
            sep="\n  ",
        )
        return 2
    claims = load_gold()
    if args.claims:
        wanted = set(args.claims.split(","))
        claims = [c for c in claims if c.claim_id in wanted]
    settings = Settings()
    configs = args.config or ["ocr-only", "default"]
    cap = args.max_spend_inr / settings.usd_inr_rate if args.allow_spend else None
    guard = SpendGuard(cap)
    runs = [asyncio.run(run_config(c, claims, settings, guard, args.allow_spend)) for c in configs]
    results = [result for result, _ in runs]
    stopped = any(stopped for _, stopped in runs)
    path = write_report(
        results, args.out, today(), settings.usd_inr_rate, partial=bool(args.claims) or stopped
    )
    inr = guard.spent_usd * settings.usd_inr_rate
    print(f"spent: ${guard.spent_usd:.4f} (₹{inr:.2f}){' - stopped at the cap' if stopped else ''}")
    print(f"report: {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
