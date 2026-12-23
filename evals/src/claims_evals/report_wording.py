"""The report on the model tasks tried with made-up wording (wording.py)."""

from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import mean

from claims_evals.results import NOT_TRIED, Tried
from claims_infra.llm.gateway import LlmCall

SCORES = ("right", "left to an officer", "wrong", NOT_TRIED)


def write_report(
    tried: Sequence[Tried], calls: Sequence[LlmCall], out: Path, today: date, ruleset: str,
    usd_inr: Decimal,
) -> Path:  # fmt: skip
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{today.isoformat()}-wording.md"
    lines = _header(today, ruleset, usd_inr) + _scores(tried) + _cases(tried)
    path.write_text("\n".join(lines + _calls(calls, usd_inr)) + "\n")
    return path


def _header(today: date, ruleset: str, usd_inr: Decimal) -> list[str]:
    return [
        f"# Unfamiliar wording, {today.isoformat()}",
        "",
        "The wording table places every bill line of the claims pack, and no pack claim raises the "
        "accident question (clause 3.1) or the exclusion question (clause 5.2). So these model "
        "tasks are tried on made-up wording (`evals/labels/unfamiliar_wording.yaml`), through the "
        "same prompts, gateway and citation check as a claim. The right answers were decided from "
        f"the clauses of `{ruleset}` before any model was asked. Reproduce with "
        "`make eval-wording`.",
        "",
        "`officer` means that no answer passed the check, so a person decides. An answer *left to "
        "an officer* costs time. A *wrong* one would change an amount with nobody looking. Cost "
        f"converts at ₹{usd_inr} per US dollar and is the live price of every call, including "
        "replays from the cache.",
        "",
    ]


def _scores(tried: Sequence[Tried]) -> list[str]:
    rows = [
        "| Task | Cases | Right | Left to an officer | Wrong | Not tried |",
        "|---|---|---|---|---|---|",
    ]
    by_task = defaultdict(list)
    for one in tried:
        by_task[one.task].append(one.score)
    for task, scores in by_task.items():
        counts = Counter(scores)
        cells = " | ".join(str(counts[score]) for score in SCORES)
        rows.append(f"| {task} | {len(scores)} | {cells} |")
    return ["## Scores", "", *rows, ""]


def _cases(tried: Sequence[Tried]) -> list[str]:
    rows = [
        "| Task | Wording | Should be | Answer | Score | Confidence | Why not |",
        "|---|---|---|---|---|---|---|",
    ]
    for one in tried:
        sure = "" if one.confidence is None else f"{one.confidence:.2f}"
        rows.append(f"| {one.task} | {one.wording} | {one.expected} | {one.answer} | {one.score} | "
                    f"{sure} | {one.note} |")  # fmt: skip
    return ["## Cases", "", *rows, ""]


def _calls(calls: Sequence[LlmCall], usd_inr: Decimal) -> list[str]:
    rows = [
        "| Task | Model | Calls | Failed | ₹ a call | Latency ms |",
        "|---|---|---|---|---|---|",
    ]
    groups = defaultdict(list)
    for call in calls:
        groups[(call.task, call.model)].append(call)
    for (task, model), made in groups.items():
        failed = sum(c.outcome not in ("ok", "cache_hit") for c in made)
        cost = sum((c.cost_usd for c in made), Decimal(0)) * usd_inr / len(made)
        latency = round(mean(c.latency_ms for c in made))
        rows.append(f"| {task} | {model} | {len(made)} | {failed} | {cost:.2f} | {latency} |")
    return ["## Model calls", "", *rows]
