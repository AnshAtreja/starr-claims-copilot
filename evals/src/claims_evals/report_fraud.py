"""The fraud part of the eval report: precision and recall of the flags against our labels."""

from collections.abc import Sequence

from claims_core.contract import FraudFlag
from claims_evals.results import ConfigResult
from claims_evals.score import FlagOutcome, FlagScore, flag_score


def fraud_summary(result: ConfigResult) -> dict[str, object]:
    score = flag_score(result.flags)
    by_code = {code: flag_score(result.flags, (code,)) for code in FraudFlag}
    return {
        "claims": len(result.flags),
        "flags_labelled": score.expected,
        "flags_raised": score.raised,
        "flags_correct": score.correct,
        "precision": score.precision,
        "recall": score.recall,
        "by_code": {code.value: vars(one) for code, one in by_code.items()},
    }


def fraud_section(results: Sequence[ConfigResult]) -> list[str]:
    codes = [code.value for code in FraudFlag]
    rows = [
        "| Configuration | Claims | Precision | Recall | " + " | ".join(codes) + " |",
        "|" + "---|" * (4 + len(codes)),
    ]
    for result in results:
        score = flag_score(result.flags)
        cells = [
            result.name,
            str(len(result.flags)),
            _share(score.precision, score.correct, score.raised),
            _share(score.recall, score.correct, score.expected),
            *(_code_cell(flag_score(result.flags, (code,))) for code in FraudFlag),
        ]
        rows.append("| " + " | ".join(cells) + " |")
    return [
        "## Fraud flags",
        "",
        "The client gave no fraud labels, so these are ours (`evals/labels/fraud_flags.yaml`), "
        "made from the page images of all 60 claims before any detector existed. Few claims carry "
        "a flag, so one more or less moves the scores a lot. Per code: flags raised correctly / "
        "flags labelled, among the claims run.",
        "",
        *rows,
        "",
        *_misses(results),
    ]


def _share(value: float | None, part: int, whole: int) -> str:
    return "n/a" if value is None else f"{value:.2f} ({part}/{whole})"


def _code_cell(score: FlagScore) -> str:
    false_alarms = score.raised - score.correct
    return f"{score.correct}/{score.expected}" + (f" +{false_alarms} false" if false_alarms else "")


def _misses(results: Sequence[ConfigResult]) -> list[str]:
    lines = ["Flags missed and false alarms:", ""]
    for result in results:
        wrong = [text for outcome in result.flags for text in _wrong(outcome)]
        lines.append(f"- {result.name}: {'; '.join(wrong) or 'none'}")
    return [*lines, ""]


def _wrong(outcome: FlagOutcome) -> list[str]:
    missed = [f"{outcome.claim_id} {code} missed" for code in outcome.expected - outcome.raised]
    false = [f"{outcome.claim_id} {code} false" for code in outcome.raised - outcome.expected]
    return sorted(missed) + sorted(false)
