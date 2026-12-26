"""The report on made-up claims whose papers are in Hindi (hindi.py)."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median

from claims_core.policy import inr
from claims_core.signals import flags
from claims_evals.hindi_cases import (
    BadlyPhotographed,
    Case,
    InOtherHands,
    Tried,
    Value,
    compare,
    copied,
    load_cases,
)
from claims_infra.llm.types import LlmTask
from claims_worker.context import ClaimRun

NO_ANSWER = "no answer"
EASY = (
    "**Real handwriting is harder**, so this shows that what is read ends in the right decision, "
    "not how well any hand is read."
)
HARD = (
    "Here each of them is a bad phone photo as well: crooked, small, out of focus and in poor "
    "light (`bad_photo.py`). A person can still read it, with effort. So this shows what happens "
    "when the models misread: whether the officer is asked."
)
HANDS = (
    "Here each claim has a hand of its own: a neat clerk, a doctor in a hurry, a felt pen, a hand "
    "that trembles, a pencil, a broad nib. A script drew them, so **a real hand is still harder**."
)
OPTIONS = {BadlyPhotographed: "--bad-photos", InOtherHands: "--other-hands"}
TITLES = {"--bad-photos": ", badly photographed", "--other-hands": ", in other hands"}
ABOUT = {"--bad-photos": HARD, "--other-hands": HANDS}
NOT_FOUND = "Not found"
KINDS = ("Right", "Right, marked", NOT_FOUND, "Wrong, marked", "Wrong, unmarked")


@dataclass(frozen=True)
class _Read:
    """What was read on one page in Hindi."""

    page: str
    values: list[Value]
    words: tuple[int, int]  # copied exactly, and on the page


def write_report(
    tried: Sequence[Tried], out: Path, today: date, config: str, usd_inr: Decimal
) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    name = _option(tried)[1:]  # "-bad-photos"
    name += "" if config == "default" else f"-{config.rpartition(':')[2]}"
    lines = [
        *_header(tried, today, config), *_scores(tried), *_pages(_read(tried)),
        *_second_look(tried, usd_inr), *_claims(tried), *_working(tried),
    ]  # fmt: skip
    path = out / f"{today.isoformat()}-hindi{name}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def as_it_should_be(case: Case, run: ClaimRun | None) -> bool:
    return all(_right(case, run))


def _right(case: Case, run: ClaimRun | None) -> tuple[bool, bool, bool]:
    """Whether the decision, the amount, and the type of claim with its flags are right."""
    if run is None or run.outcome is None:
        return False, False, False
    got, want = run.outcome, case.expect
    rest = got.claim_type == want.claim_type and set(flags(run.signals)) == want.flags
    return got.decision == want.decision, got.payable == want.payable, rest


def _option(tried: Sequence[Tried]) -> str:
    """Which claims these are, as hindi.py is told; "" for the first seven."""
    return OPTIONS.get(type(tried[0].case), "")


def _left_out(tried: Sequence[Tried]) -> list[str]:
    ids = {one.case.id for one in tried}
    return [case.id for case in load_cases(type(tried[0].case)) if case.id not in ids]


def _command(tried: Sequence[Tried], config: str) -> str:
    """What to type for the same report."""
    options = [option] if (option := _option(tried)) else []
    options += [f"--config {config}"] * (config != "default")
    if _left_out(tried):
        options.append(f"--claims {','.join(one.case.id for one in tried)}")
    return "make eval-hindi" + (f' ARGS="{" ".join(options)}"' if options else "")


def _header(tried: Sequence[Tried], today: date, config: str) -> list[str]:
    option, left_out = _option(tried), _left_out(tried)
    labels = tried[0].case.labels.name
    models = {call.model for one in tried for call in one.calls if call.task == LlmTask.READ_HINDI}
    return [
        f"# Papers in Hindi on made-up claims{TITLES.get(option, '')}, {today.isoformat()}",
        "",
        "No page of the claims pack is in Hindi, so papers in Hindi are tried on made-up claims "
        f"(`evals/labels/{labels}`), whose answers were worked out by hand first. Each goes "
        "through the worker's own stages twice: *before* is without the stage for Hindi, *after* "
        "is with it. The pages were drawn to look like handwriting. " + ABOUT.get(option, EASY),
        "",
        f"Read a second time by {', '.join(sorted(models)) or 'no model'}. Reproduce with "
        f"`{_command(tried, config)}`.",
        "",
        *([f"**Not tried here:** {', '.join(left_out)}.", ""] if left_out else []),
    ]


def _scores(tried: Sequence[Tried]) -> list[str]:
    rows = []
    for name in ("before", "after"):
        right = [_right(one.case, getattr(one, name)) for one in tried]
        counts = [f"{sum(column)}/{len(tried)}" for column in zip(*right, strict=True)]
        rows.append(f"| {name.capitalize()} | {' | '.join(counts)} |")
    return [
        "## Scores", "",
        "| | Decision | Payable exact | Flags and claim type |", "|---|---|---|---|", *rows, "",
    ]  # fmt: skip


def _read(tried: Sequence[Tried]) -> list[_Read]:
    return [
        _Read(f"{case.id} {side}", compare(case, side, reading), copied(case, side, reading))
        for case, side, reading in (
            (one.case, side, page.reading) for one in tried for side, page in one.pages().items()
        )
        if reading is not None
    ]


def _pages(read: Sequence[_Read]) -> list[str]:
    everything = _Read(
        "**All**",
        [value for one in read for value in one.values],
        (sum(one.words[0] for one in read), sum(one.words[1] for one in read)),
    )
    wrong = [
        f"- {one.page}, {value.name.replace('_', ' ')}: should be *{value.wanted}*, was "
        f"{_was(value)}"
        for one in read for value in one.values if not value.right
    ]  # fmt: skip
    return [
        "## What was read on the pages in Hindi",
        "",
        "*Marked* means that the workbench asks the officer to compare the value with the page. "
        "What must not happen is the last column: a wrong value that is shown as sure.",
        "",
        f"| Page | Words copied exactly | {' | '.join(KINDS)} |",
        "|---|---|---|---|---|---|---|",
        *map(_row, (*read, everything)),
        "",
        *(["Values that are not right:", "", *wrong, ""] if wrong else []),
    ]


def _was(value: Value) -> str:
    return f"*{value.got}*, {_kind(value).partition(', ')[2]}" if value.got else NOT_FOUND.lower()


def _kind(value: Value) -> str:
    if value.got is None:
        return NOT_FOUND
    if value.right:
        return "Right" if value.sure else "Right, marked"
    return "Wrong, unmarked" if value.sure else "Wrong, marked"


def _row(read: _Read) -> str:
    counts = Counter(map(_kind, read.values))
    cells = " | ".join(str(counts[kind]) for kind in KINDS)
    return f"| {read.page} | {read.words[0]}/{read.words[1]} | {cells} |"


def _second_look(tried: Sequence[Tried], usd_inr: Decimal) -> list[str]:
    calls = [call for one in tried for call in one.calls if call.task == LlmTask.READ_HINDI]
    if not calls:
        return []
    everything = [call for one in tried for call in one.calls]
    page, claim = (
        sum((call.cost_usd for call in paid), Decimal(0)) * usd_inr / number
        for paid, number in ((calls, len(calls)), (everything, len(tried)))
    )
    seconds = [call.latency_ms / 1000 for call in calls]
    return [
        f"The second reading costs ₹{page:.2f} a page (at ₹{usd_inr} per US dollar) and takes "
        f"{median(seconds):.0f} s for the page in the middle, {max(seconds):.0f} s at most. With "
        f"everything that models do for it, a claim of these costs ₹{claim:.2f}.",
        "",
    ]


def _claims(tried: Sequence[Tried]) -> list[str]:
    rows = [
        "| Claim | What it tries | Should be | Before | After |", "|---|---|---|---|---|",
    ]  # fmt: skip
    for one in tried:
        want = one.case.expect
        should = ", ".join([want.decision, inr(want.payable), *sorted(want.flags)])
        after = _got(one.after)
        rows.append(
            f"| {one.case.id} | {one.case.tries} | {should} | {_got(one.before)} | "
            f"{'as it should be' if as_it_should_be(one.case, one.after) else f'**{after}**'} |"
        )
    return ["## Claims", "", *rows, ""]


def _got(run: ClaimRun | None) -> str:
    if run is None or run.outcome is None:
        return NO_ANSWER
    return ", ".join([run.outcome.decision, inr(run.outcome.payable), *sorted(flags(run.signals))])


def _working(tried: Sequence[Tried]) -> list[str]:
    lines = ["## How each answer was worked out, and the reasons given", ""]
    for one in tried:
        outcome = one.after.outcome if one.after else None
        reasons = "; ".join(outcome.reasons) if outcome else NO_ANSWER
        lines.append(f"- **{one.case.id}**: {one.case.worked_out} Reasons given: *{reasons}*")
    return lines
