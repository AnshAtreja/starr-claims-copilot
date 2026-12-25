"""Run the evals: python -m claims_evals.run [options] (see --help).

Runs the worker's own pipeline stages in memory, once per configuration, and writes a report to
evals/reports/. The client's 20 gold claims score the five fields of the brief and the decision,
payable, clauses and reason; every claim run scores the fraud flags. Claims run in claim order, as
they reached the insurer, so the first claim to present a bill is the one that is not a duplicate.

The insurer's core system is not asked, so that the same commit always gives the same numbers. But
only the core knows when a policy first started, so without it no waiting period is checked. --core
asks it, as the deployed copy does (CORE_USE_MOCK chooses which core), prints where its records
differ from the documents, and writes a report of its own.
"""

import argparse
import asyncio
import sys
from contextlib import nullcontext
from datetime import date
from decimal import Decimal
from pathlib import Path

from claims_core.adjudication import FindingKind
from claims_core.checks import ProblemCode
from claims_core.contract import EVAL_RESULT_FIELDS
from claims_core.decision import Outcome
from claims_core.signals import flags
from claims_evals.budget import SpendGuard
from claims_evals.configs import OCR_ONLY, PACK_ANSWERS, CallCollector, build_deps
from claims_evals.dataset import ROOT, Gold, PackClaim, load_pack, verify_pack
from claims_evals.options import REPORTS, parse, shown
from claims_evals.report import write_report
from claims_evals.results import ClaimOutcome, ConfigResult, Rejection
from claims_evals.score import DecisionOutcome, FlagOutcome, score_claim
from claims_infra.core_system.factory import connect_core
from claims_infra.errors import CacheMissError, LlmError
from claims_infra.settings import Settings
from claims_worker.context import ClaimFile, ClaimRun, Deps
from claims_worker.pipeline import run_pipeline

# With --core, unless --out names another folder: the mock's records are no result to commit.
CORE_REPORTS = ROOT / "data" / "work" / "evals"
BOTH = [OCR_ONLY, "default"]  # what `make eval` compares unless --config says otherwise
NO_ANSWERS = """\
No model is scored: what the models answered about the claims pack is not in the repo, because it
repeats what stands in the documents. To ask them with your own key, about ₹0.45 a claim:
  make eval ARGS="--allow-spend --max-spend-inr 40\""""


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
    core = core_differences(run) if deps.policies else ()
    return ClaimOutcome(claim.claim_id, fields, decision, raised, calls, dict(run.stage_ms), error,
                        core, rejection(run))  # fmt: skip


def rejection(run: ClaimRun) -> Rejection | None:
    if run.adjudication is None or run.outcome is None:
        return None
    found = [f for f in run.adjudication.findings if f.kind is FindingKind.REJECT]
    clauses = tuple(sorted({f.clause_id for f in found if f.clause_id}))
    if not clauses:
        return None
    return Rejection(run.outcome.decision.value, clauses, run.adjudication.payable)


def core_differences(run: ClaimRun) -> tuple[str, ...]:
    """Where the core system's record of the policy differs from the documents, or why it has none.
    Says what differs, not the values: they are personal."""
    notes = run.member.notes if run.member else ()
    problems = run.facts.problems if run.facts else ()
    return (*notes, *(p.detail for p in problems if p.code is ProblemCode.OTHER_MEMBER))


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
    config: str,
    claims: list[PackClaim],
    settings: Settings,
    guard: SpendGuard,
    *,
    allow_spend: bool,
    ask_core: bool,
    on: date,
) -> tuple[ConfigResult, bool]:
    """The results, and whether the spending cap stopped the run before every claim was done."""
    name = f"{config}, with the core" if ask_core else config
    collector = CallCollector()
    outcomes: list[ClaimOutcome] = []
    async with connect_core(settings) if ask_core else nullcontext() as core:
        deps = build_deps(
            config, settings, collector, allow_spend=allow_spend, policies=core, on=on
        )
        for claim in claims:  # one claim at a time, so each claim's model calls are its own
            if not guard.can_afford_next():
                print(f"  {name:28s} stopped before {claim.claim_id}: spending cap reached")
                return ConfigResult(name, outcomes), True
            outcome = await run_claim(claim, deps, collector)
            guard.add_claim(outcome.calls)
            print(f"  {name:28s} {claim.claim_id}: {_status(outcome)}", flush=True)
            outcomes.append(outcome)
    return ConfigResult(name, outcomes), False


def _status(outcome: ClaimOutcome) -> str:
    if outcome.error:
        return outcome.error
    read = f"{sum(o.status == 'correct' for o in outcome.fields)}/5 fields, "
    found = ", ".join(sorted(outcome.flags.raised)) or "no flags"
    return "; ".join([(read if outcome.fields else "") + found, *outcome.core])


def pick_claims(claims: list[PackClaim], chosen: str) -> list[PackClaim]:
    """`chosen` is --claims: the whole pack, the client's gold claims, or comma-separated ids."""
    if chosen == "pack":
        return claims
    if chosen == "gold":
        return [claim for claim in claims if claim.gold is not None]
    wanted = set(chosen.split(","))
    return [claim for claim in claims if claim.claim_id in wanted]


def pick_configs(
    chosen: list[str] | None, *, allow_spend: bool, answers: Path = PACK_ANSWERS
) -> list[str]:
    """Those that can run here: models need a budget, or the answers they gave earlier."""
    configs = chosen or BOTH
    if allow_spend or answers.is_dir() or configs == [OCR_ONLY]:
        return configs
    print(NO_ANSWERS)
    return [config for config in configs if config == OCR_ONLY]


def command(configs: list[str], claims: str, *, core: bool) -> str:
    """What to type for the same report: a shorter command would drop a configuration from it."""
    options = [f"--config {config}" for config in configs if configs != BOTH]
    options += [f"--claims {claims}"] if claims != "pack" else []
    options += ["--core"] if core else []
    return f'make eval ARGS="{" ".join(options)}"' if options else "make eval"


def _arguments(argv: list[str] | None) -> argparse.Namespace:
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
        "--core", action="store_true", help="look every policy up in the core system"
    )
    return parse(parser, argv)


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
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
    configs = pick_configs(args.config, allow_spend=args.allow_spend)
    if not configs:
        return 2
    for config in configs:
        result, cut_short = asyncio.run(run_config(
            config, claims, settings, guard, allow_spend=args.allow_spend, ask_core=args.core,
            on=args.date,
        ))  # fmt: skip
        results.append(result)
        stopped = stopped or cut_short
    asked = "the mock core" if settings.core_use_mock else "the insurer's core system"
    path = write_report(
        results, args.out or (CORE_REPORTS if args.core else REPORTS), args.date,
        settings.usd_inr_rate, core=asked if args.core else None,
        partial=stopped or args.claims != "pack",
        command=command(configs, args.claims, core=args.core),
    )  # fmt: skip
    inr = guard.spent_usd * settings.usd_inr_rate
    print(f"spent: ${guard.spent_usd:.4f} (₹{inr:.2f}){' - stopped at the cap' if stopped else ''}")
    print(f"report: {shown(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
