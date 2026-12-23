"""Try the model tasks on wording the claims pack never uses: python -m claims_evals.wording.

The wording table places every bill line of the pack, and no pack claim raises the accident or the
exclusion question, so `make eval` says nothing about how a model answers those. The made-up cases
in evals/labels/unfamiliar_wording.yaml do. Each goes through the prompt, the gateway and the
citation check that a claim's would, and scores right, left to an officer, or wrong. Only a wrong
answer would change an amount with nobody looking.
"""

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable, Sequence
from decimal import Decimal
from functools import partial
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from claims_core.adjudication import BillLine, ClauseAnswer, PricedLine, Question, Treatment
from claims_core.citations import AnswerProposal, LineProposal, verify_answer, verify_line
from claims_core.policy import Ruleset
from claims_core.ports import ClauseInterpreter, LineCategoriser
from claims_evals.budget import SpendGuard
from claims_evals.configs import CallCollector, build_deps
from claims_evals.dataset import ROOT, today
from claims_evals.report_wording import write_report
from claims_evals.results import NOT_TRIED, OFFICER, Tried
from claims_infra.errors import CacheMissError, LlmUnavailableError
from claims_infra.settings import Settings
from claims_worker.context import Deps

CASES = ROOT / "evals" / "labels" / "unfamiliar_wording.yaml"
REPORTS = ROOT / "evals" / "reports"

type Attempt = Callable[[], Awaitable[list[Tried]]]


class _Label(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class LineCase(_Label):
    text: str
    expect: str

    def got(self, answer: str, confidence: float | None = None, note: str = "") -> Tried:
        return Tried("bill line", self.text, self.expect, answer, confidence, note)


class TreatmentCase(_Label):
    question: Question
    diagnosis: str
    icd10: str | None = None
    procedure: str
    expect: str

    def treatment(self) -> Treatment:
        return Treatment(self.diagnosis, self.icd10, self.procedure, hospital=None)

    def got(self, answer: str, confidence: float | None = None, note: str = "") -> Tried:
        wording = f"{self.diagnosis}; {self.procedure}"
        return Tried(self.question.value, wording, self.expect, answer, confidence, note)


class Cases(_Label):
    ruleset: str
    bill_lines: tuple[LineCase, ...]
    treatments: tuple[TreatmentCase, ...]


def load_cases(path: Path = CASES) -> Cases:
    return Cases.model_validate(yaml.safe_load(path.read_text()))


async def place_lines(
    cases: Sequence[LineCase], categoriser: LineCategoriser, ruleset: Ruleset
) -> list[Tried]:
    """All the lines in one call, as for a claim."""
    lines = [BillLine("made-up", n, case.text, None) for n, case in enumerate(cases)]
    proposals: Sequence[LineProposal | None]
    try:
        proposals = await categoriser.categorise(lines, ruleset)
    except LlmUnavailableError:
        proposals = [None] * len(lines)
    tried = []
    for case, line, proposal in zip(cases, lines, proposals, strict=True):
        checked = verify_line(line, proposal, ruleset)
        confidence = proposal.confidence if proposal else None
        tried.append(case.got(_placed(checked), confidence, checked.note))
    return tried


async def ask(case: TreatmentCase, interpreter: ClauseInterpreter, ruleset: Ruleset) -> list[Tried]:
    """One call for one question, as for a claim."""
    proposal: AnswerProposal | None
    try:
        proposal = await interpreter.interpret(case.question, case.treatment(), ruleset)
    except LlmUnavailableError:
        proposal = None
    checked = verify_answer(case.question, proposal, ruleset)
    confidence = proposal.confidence if proposal else None
    return [case.got(_settled(checked), confidence, checked.note)]


def _placed(line: PricedLine) -> str:
    return OFFICER if line.category is None else _with_item(line.category.value, line.item)


def _settled(answer: ClauseAnswer) -> str:
    if answer.applies is None:
        return OFFICER
    return _with_item("yes" if answer.applies else "no", answer.item)


def _with_item(answer: str, item: str | None) -> str:
    return f"{answer} ({item})" if item else answer


async def run_cases(
    cases: Cases, deps: Deps, guard: SpendGuard, collector: CallCollector
) -> list[Tried]:
    assert deps.categoriser is not None
    assert deps.interpreter is not None
    ruleset = next(r for r in deps.rulebook.rulesets if r.version == cases.ruleset)
    steps: list[tuple[Sequence[LineCase | TreatmentCase], Attempt]] = [
        (cases.bill_lines, partial(place_lines, cases.bill_lines, deps.categoriser, ruleset)),
        *(((case,), partial(ask, case, deps.interpreter, ruleset)) for case in cases.treatments),
    ]
    tried: list[Tried] = []
    for batch, attempt in steps:
        if not guard.can_afford_next():
            tried += [case.got(NOT_TRIED, note="the spending cap was reached") for case in batch]
            continue
        before = len(collector.calls)
        try:
            tried += await attempt()
        except CacheMissError:
            note = "no recorded reply: run with --allow-spend"
            tried += [case.got(NOT_TRIED, note=note) for case in batch]
        guard.add_claim(collector.calls[before:])
    return tried


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", default="default", help="default, or e.g. categorise=<route>+interpret=<route>"
    )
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


def main(argv: list[str] | None = None) -> int:
    args = _arguments(argv)
    cases, settings, collector = load_cases(), Settings(), CallCollector()
    guard = SpendGuard(args.max_spend_inr / settings.usd_inr_rate if args.allow_spend else None)
    deps = build_deps(args.config, settings, collector, allow_spend=args.allow_spend)
    tried = asyncio.run(run_cases(cases, deps, guard, collector))
    for one in tried:
        why = f" ({one.note})" if one.note else ""
        print(f"  {one.score:18s} {one.task}: {one.wording} -> {one.answer}{why}")
    inr = guard.spent_usd * settings.usd_inr_rate
    print(f"spent: ${guard.spent_usd:.4f} (₹{inr:.2f})")
    path = write_report(tried, collector.calls, REPORTS, today(), cases.ruleset,
                        settings.usd_inr_rate)  # fmt: skip
    print(f"report: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
