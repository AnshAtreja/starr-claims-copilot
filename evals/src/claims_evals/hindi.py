"""Try claims whose papers are in Hindi: python -m claims_evals.hindi.

No page of the claims pack is in Hindi, so `make eval` says only that everything else stays as it
was. The claims in evals/labels/hindi*.yaml say how much is read right and whether the claims end as
they should. Each goes through the worker's own stages twice: without the stage for Hindi, and with
it. The models' answers come from evals/recorded/ unless --allow-spend is given.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence

from claims_evals.budget import SpendGuard
from claims_evals.configs import MADE_UP_ANSWERS, CallCollector, build_deps
from claims_evals.hindi_cases import BadlyPhotographed, Case, InOtherHands, Tried, load_cases
from claims_evals.options import REPORTS, parse, shown
from claims_evals.report_hindi import as_it_should_be, write_report
from claims_infra.errors import LlmError
from claims_infra.settings import Settings
from claims_worker.context import ClaimRun, Deps
from claims_worker.pipeline import STAGES, Stage, run_pipeline

WITHOUT_HINDI = tuple((name, stage) for name, stage in STAGES if name != "hindi")


async def run_case(
    case: Case, deps: Deps, stages: Sequence[tuple[str, Stage]] = STAGES
) -> ClaimRun | None:
    ruleset = deps.rulebook.ruleset(case.plan, case.admitted)
    assert ruleset is not None, "every case has a plan and a date with rules"
    files = case.files(ruleset.plan_names[0])
    run = ClaimRun(case.id, files, case.policy_number, network=case.network)
    try:
        await run_pipeline(run, deps, stages=stages)
    except LlmError as exc:
        print(f"  {case.id}: {type(exc).__name__}: {exc}")
        return None
    return run


async def run_cases(
    cases: Sequence[Case], deps: Deps, guard: SpendGuard, collector: CallCollector
) -> list[Tried]:
    tried = []
    for case in cases:
        if not guard.can_afford_next():
            tried.append(Tried(case, None, None))
            continue
        begin = len(collector.calls)
        before = await run_case(case, deps, WITHOUT_HINDI)
        between = len(collector.calls)
        after = await run_case(case, deps)
        guard.add_claim(collector.calls[begin:])
        tried.append(Tried(case, before, after, tuple(collector.calls[between:])))
    return tried


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--config", default="default", help="default, or hindi=<route>")
    which = parser.add_mutually_exclusive_group()
    which.add_argument(
        "--bad-photos", action="store_const", dest="kind", const=BadlyPhotographed, default=Case,
        help="the same pages, but hard to read (bad_photo.py)",
    )  # fmt: skip
    which.add_argument(
        "--other-hands", action="store_const", dest="kind", const=InOtherHands,
        help="six more claims, each in a handwriting of its own",
    )  # fmt: skip
    parser.add_argument("--claims", help="comma-separated ids, if not all of them")
    return parse(parser, argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _arguments(argv)
    settings, collector = Settings(), CallCollector()
    guard = SpendGuard(args.max_spend_inr / settings.usd_inr_rate if args.allow_spend else None)
    deps = build_deps(args.config, settings, collector, allow_spend=args.allow_spend,
                      answers=MADE_UP_ANSWERS, on=args.date)  # fmt: skip
    cases = load_cases(args.kind)
    if args.claims:
        cases = tuple(case for case in cases if case.id in args.claims.split(","))
    tried = asyncio.run(run_cases(cases, deps, guard, collector))
    for one in tried:
        got = one.after.outcome if one.after else None
        print(
            f"  {one.case.id} {'right' if as_it_should_be(one.case, one.after) else 'WRONG'}: "
            f"{f'{got.decision} {got.payable}' if got else 'no answer'}"
        )
    print(f"spent: ₹{guard.spent_usd * settings.usd_inr_rate:.2f}")
    path = write_report(tried, args.out or REPORTS, args.date, args.config, settings.usd_inr_rate)
    print(f"report: {shown(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
