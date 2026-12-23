"""Write the eval report (Markdown for people, JSON for diffs) to evals/reports/.

No names or diagnoses appear in the report: misses show dates, amounts, decisions and clause
numbers only, since the report is committed. Reason texts are scored but never printed (a sub-limit
reason names the condition). The gold labels themselves stay in data/raw/ (gitignored).
"""

import json
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import mean

from claims_core.contract import EVAL_RESULT_FIELDS
from claims_core.policy import inr
from claims_evals.report_fraud import fraud_section, fraud_summary
from claims_evals.results import ConfigResult
from claims_evals.score import decision_score, f1
from claims_worker import pipeline

SHOWN_VALUES = {"admission_date", "discharge_date", "total_billed"}  # not personal on their own
STAGES = tuple(name for name, _ in pipeline.STAGES)


def summary(result: ConfigResult, usd_inr: Decimal) -> dict[str, object]:
    claims = max(len(result.claims), 1)
    score = f1(result.fields)
    live = sum((c.cost_usd for c in result.calls), Decimal(0))
    spent = sum((c.cost_usd for c in result.calls if c.outcome != "cache_hit"), Decimal(0))
    per_field = {
        name: _accuracy([o.status for o in result.fields if o.field == name])
        for name in EVAL_RESULT_FIELDS
    }
    stage_ms = {s: round(mean(c.stage_ms.get(s, 0) for c in result.claims)) for s in STAGES}
    decisions = decision_score(result.decisions)
    return {
        "configuration": result.name,
        "claims": len(result.claims),
        "gold_claims": len(result.decisions),
        "claims_failed": sum(c.error is not None for c in result.claims),
        "field_f1": round(score.f1, 4),
        "precision": round(score.precision, 4),
        "recall": round(score.recall, 4),
        "fields_correct": f"{score.correct}/{score.total}",
        "field_accuracy": per_field,
        "decisions_correct": f"{decisions.decisions}/{decisions.total}",
        "payable_exact": f"{decisions.payable_exact}/{decisions.total}",
        "payable_mean_abs_error_inr": str(decisions.mean_abs_error),
        "payable_max_abs_error_inr": str(decisions.max_abs_error),
        "clauses_correct": f"{decisions.clauses}/{decisions.total}",
        "reasons_correct": f"{decisions.reasons}/{decisions.total}",
        "fraud": fraud_summary(result),
        "inr_per_claim": str((live * usd_inr / claims).quantize(Decimal("0.01"))),
        "usd_per_claim": str((live / claims).quantize(Decimal("0.000001"))),
        "inr_spent_this_run": str((spent * usd_inr).quantize(Decimal("0.01"))),
        "model_calls_per_claim": round(len(result.calls) / claims, 2),
        "stage_ms_mean": stage_ms,
    }


def _accuracy(statuses: list[str]) -> float:
    return round(sum(s == "correct" for s in statuses) / len(statuses), 4) if statuses else 0.0


def write_report(
    results: Sequence[ConfigResult], out: Path, today: date, usd_inr: Decimal, *,
    core: str | None, partial: bool, command: str,
) -> Path:  # fmt: skip
    """`core` names the core system that was asked about each policy, if one was; `command` is
    what to type to get the same report."""
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{today.isoformat()}-claims" + ("-with-core" if core else "")
    stem += "-partial" if partial else ""
    summaries = [summary(r, usd_inr) for r in results]
    (out / f"{stem}.json").write_text(json.dumps(summaries, indent=2) + "\n")
    lines = _header(today, usd_inr, core, command) + _decisions(summaries) + _rejections(results)
    lines += _table(summaries)
    lines += fraud_section(results) + _latency(summaries) + _calls(results)
    lines += _decision_misses(results) + _misses(results)
    (out / f"{stem}.md").write_text("\n".join(lines) + "\n")
    return out / f"{stem}.md"


def _header(today: date, usd_inr: Decimal, core: str | None, command: str) -> list[str]:
    asked = (
        f"Every policy was looked up in {core}, which knows when it first started, so the waiting "
        "periods (clauses 3.1 and 3.2) apply."
        if core
        else "The core system was not asked. Only it knows when a policy first started, so no "
        "waiting period (clauses 3.1 and 3.2) was checked."
    )
    return [
        f"# Claims eval, {today.isoformat()}",
        "",
        "Claims pack `starr_claims_v1` (verified against `data/manifest.sha256`): 60 claims, of "
        "which the client labelled 20 (the gold set). Each claim runs the worker's own stages, "
        "from the files to the decision, in claim order. Scored on the gold claims: the decision, "
        "the payable in whole rupees, the clauses applied, the reason text, and the fields "
        f"{', '.join(EVAL_RESULT_FIELDS)}. Scored on every claim run: the fraud flags. Cost "
        f"converts at ₹{usd_inr} per US dollar and is the live price of every call, including "
        "replays from the cache.",
        "",
        f"{asked} Reproduce with `{command}`.",
        "",
        "Configurations: `ocr-only` uses no model, `default` uses the routes in settings "
        "(ADR-0008), and the others change the route of the task they name. The model calls table "
        "shows which model answered.",
        "",
    ]


def _decisions(summaries: list[dict[str, object]]) -> list[str]:
    rows = [
        "| Configuration | Decision | Payable exact | Mean abs error ₹ | Max error ₹ | Clauses "
        "| Reason text |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in summaries:
        rows.append(
            f"| {s['configuration']} | {s['decisions_correct']} | {s['payable_exact']} | "
            f"{s['payable_mean_abs_error_inr']} | {s['payable_max_abs_error_inr']} | "
            f"{s['clauses_correct']} | {s['reasons_correct']} |"
        )
    return ["## Decisions", "", *rows, ""]


def _rejections(results: Sequence[ConfigResult]) -> list[str]:
    rows = [
        "| Configuration | Claim | Decision | Clause | Payable otherwise |",
        "|---|---|---|---|---|",
    ]
    for result in results:
        rejected = [(c.claim_id, c.rejection) for c in result.claims if c.rejection]
        for claim_id, r in rejected:
            clauses = ", ".join(r.clauses)
            rows.append(f"| {result.name} | {claim_id} | {r.decision} | {clauses} | "
                        f"{inr(r.otherwise)} |")  # fmt: skip
        total = sum((r.otherwise for _, r in rejected), Decimal(0))
        rows.append(f"| {result.name} | {len(rejected)} in all | | | {inr(total)} |")
    return [
        "## Rejected claims",
        "",
        "Claims that a clause makes not payable, and what would have been paid without it. When "
        "the documents are in doubt too, the claim stays a query, for ₹0. Only a gold claim has a "
        "label that confirms the rejection.",
        "",
        *rows,
        "",
    ]


def _table(summaries: list[dict[str, object]]) -> list[str]:
    head = "| Configuration | Field F1 | Precision | Recall | " + " | ".join(EVAL_RESULT_FIELDS)
    head += " | ₹ per claim | Model calls per claim | Failed claims |"
    rows = [head, "|" + "---|" * (8 + len(EVAL_RESULT_FIELDS) - 1)]
    for s in summaries:
        acc = s["field_accuracy"]
        assert isinstance(acc, dict)
        scores = [
            f"{s['field_f1']:.3f}",
            f"{s['precision']:.3f}",
            f"{s['recall']:.3f}",
            *(f"{acc[f]:.0%}" for f in EVAL_RESULT_FIELDS),
        ]
        cells = [
            str(s["configuration"]),
            *(scores if s["gold_claims"] else ["n/a"] * len(scores)),  # nothing was scored
            str(s["inr_per_claim"]),
            str(s["model_calls_per_claim"]),
            str(s["claims_failed"]),
        ]
        rows.append("| " + " | ".join(cells) + " |")
    return ["## Fields", "", *rows, ""]


def _latency(summaries: list[dict[str, object]]) -> list[str]:
    rows = [
        "| Configuration | " + " | ".join(STAGES) + " | total |",
        "|" + "---|" * (len(STAGES) + 2),
    ]
    for s in summaries:
        ms = s["stage_ms_mean"]
        assert isinstance(ms, dict)
        cells = [str(ms[stage]) for stage in STAGES] + [str(sum(ms.values()))]
        rows.append(f"| {s['configuration']} | " + " | ".join(cells) + " |")
    return ["## Latency per step (mean ms per claim)", "", *rows, ""]


def _calls(results: Sequence[ConfigResult]) -> list[str]:
    rows = [
        "| Configuration | Task | Model | Calls | Replayed | Failed | Mean latency ms | Cost $ |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for result in results:
        groups = defaultdict(list)
        for call in result.calls:
            groups[(call.task, call.model)].append(call)
        for (task, model), calls in sorted(groups.items()):
            failed = sum(c.outcome not in ("ok", "cache_hit") for c in calls)
            replayed = sum(c.outcome == "cache_hit" for c in calls)
            cost = sum((c.cost_usd for c in calls), Decimal(0)).quantize(Decimal("0.0001"))
            latency = round(mean(c.latency_ms for c in calls))
            rows.append(f"| {result.name} | {task} | {model} | {len(calls)} | {replayed} | "
                        f"{failed} | {latency} | {cost} |")  # fmt: skip
    return ["## Model calls", "", *rows, ""]


def _decision_misses(results: Sequence[ConfigResult]) -> list[str]:
    lines = ["## Decision misses", "", "Reason texts are not shown; decisions and amounts are."]
    for result in results:
        lines += ["", f"### {result.name}", ""]
        wrong = [
            d for d in result.decisions
            if not (d.decision_correct and d.payable_exact and d.clauses_correct
                    and d.reason_correct)
        ]  # fmt: skip
        for d in wrong:
            got = f"{d.decision} {d.payable}" if d.decision else "not finished"
            lines.append(
                f"- {d.claim_id}: got {got} [{', '.join(d.clauses)}], expected "
                f"{d.expected_decision} {d.expected_payable} [{', '.join(d.expected_clauses)}]"
                + ("" if d.reason_correct or not d.decision else "; reason text differs")
            )
        if not wrong:
            lines.append("- none")
    return [*lines, ""]


def _misses(results: Sequence[ConfigResult]) -> list[str]:
    lines = ["## Field misses", "", "Names and diagnoses are not shown; dates and amounts are."]
    for result in results:
        lines += ["", f"### {result.name}", ""]
        failed = [c for c in result.claims if c.error]
        lines += [f"- {c.claim_id}: not run ({c.error})" for c in failed]
        for o in result.fields:
            if o.status == "correct" or any(c.claim_id == o.claim_id for c in failed):
                continue
            shown = f": got {o.predicted}, expected {o.expected}" if o.field in SHOWN_VALUES else ""
            lines.append(f"- {o.claim_id} {o.field} {o.status}{shown}")
        if len(lines) and lines[-1] == "":
            lines.append("- none")
    return lines
