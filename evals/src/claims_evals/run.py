"""Run the evals: python -m claims_evals.run [options] (see --help).

Runs the worker's own pipeline stages in memory, once per configuration, and writes a report to
evals/reports/. The client's 20 gold claims score the five fields of the brief and the decision,
payable, clauses and reason; every claim run scores the fraud flags. Claims run in claim order, as
they reached the insurer, so the first claim to present a bill is the one that is not a duplicate.
"""

import argparse
import asyncio
import sys
from decimal import Decimal
from pathlib import Path

from claims_core.contract import EVAL_RESULT_FIELDS
from claims_core.decision import Outcome
from claims_core.signals import flags
from claims_evals.budget import SpendGuard
from claims_evals.configs import OCR_ONLY, CallCollector, build_deps
from claims_evals.dataset import ROOT, Gold, PackClaim, load_pack, today, verify_pack
from claims_evals.report import write_report
from claims_evals.results import ClaimOutcome, ConfigResult
from claims_evals.score import DecisionOutcome, FlagOutcome, score_claim
from claims_infra.errors import CacheMissError, LlmError
from claims_infra.settings import Settings
from claims_worker.context import ClaimFile, ClaimRun, Deps
from claims_worker.pipeline import run_pipeline

REPORTS = ROOT / "evals" / "reports"


async def run_claim(claim: PackClaim, deps: Deps, collector: CallCollector) -> ClaimOutcome:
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
    fields, decision = [], None
    if claim.gold is not None:
        read = {name: run.facts.value(name) if run.facts else None for name in EVAL_RESULT_FIELDS}
        fields = score_claim(claim.claim_id, read, claim.gold.fields)
        decision = score_decision(claim.claim_id, claim.gold, run.outcome if not error else None)
    raised = FlagOutcome(claim.claim_id, frozenset(flags(run.signals)), claim.flags)
    calls = collector.calls[first_call:]
    return ClaimOutcome(claim.claim_id, fields, decision, raised, calls, dict(run.stage_ms), error)


def score_decision(claim_id: str, gold: Gold, outcome: Outcome | None) -> DecisionOutcome:
    return DecisionOutcome(
        claim_id=claim_id,
        decision=outcome.decision.value if outcome else None,
        payable=outcome.payable if outcome else None,
        clauses=outcome.clauses if outcome else (),
        reason="; ".join(outcome.reasons) if outcome else "",
        expected_decision=gold.decision,
        expected_payable=Decimal(gold.payable_amount),
        expected_clauses=gold.policy_clauses,
        expected_reason=gold.reason,
    )


async def run_config(
    config: str, claims: list[PackClaim], settings: Settings, guard: SpendGuard, allow_spend: bool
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
        print(f"  {config:28s} {claim.claim_id}: {_status(outcome)}", flush=True)
        outcomes.append(outcome)
    return ConfigResult(config, outcomes), False


def _status(outcome: ClaimOutcome) -> str:
    if outcome.error:
        return outcome.error
    read = f"{sum(o.status == 'correct' for o in outcome.fields)}/5 fields, "
    found = ", ".join(sorted(outcome.flags.raised)) or "no flags"
    return (read if outcome.fields else "") + found


def pick_claims(claims: list[PackClaim], chosen: str) -> list[PackClaim]:
    """`chosen` is --claims: the whole pack, the client's gold claims, or comma-separated ids."""
    if chosen == "pack":
        return claims
    if chosen == "gold":
        return [claim for claim in claims if claim.gold is not None]
    wanted = set(chosen.split(","))
    return [claim for claim in claims if claim.claim_id in wanted]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", action="append", help="repeatable; default: ocr-only and default"
    )
    parser.add_argument(
        "--claims",
        default="pack",
        help="pack (all 60, the default), gold (the 20 the client labelled) or comma-separated ids",
    )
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
    pack, settings = load_pack(), Settings()
    guard = SpendGuard(args.max_spend_inr / settings.usd_inr_rate if args.allow_spend else None)
    claims = pick_claims(pack, args.claims)
    results, stopped = [], False
    for config in args.config or [OCR_ONLY, "default"]:
        result, cut_short = asyncio.run(
            run_config(config, claims, settings, guard, args.allow_spend)
        )
        results.append(result)
        stopped = stopped or cut_short
    partial = stopped or args.claims != "pack"
    path = write_report(results, args.out, today(), settings.usd_inr_rate, partial=partial)
    inr = guard.spent_usd * settings.usd_inr_rate
    print(f"spent: ${guard.spent_usd:.4f} (₹{inr:.2f}){' - stopped at the cap' if stopped else ''}")
    print(f"report: {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
