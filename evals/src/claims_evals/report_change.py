"""The report on a change request tried on made-up claims (change_request.py)."""

from collections.abc import Sequence
from datetime import date
from pathlib import Path

from claims_core.decision import Outcome
from claims_core.policy import inr
from claims_evals.change_cases import ChangeRequest, Expected, Tried
from claims_evals.configs import OCR_ONLY

NETWORK = {True: "in", False: "outside", None: "not known"}
NO_ANSWER = "no answer"
PRINTS = "The papers are clean prints, so this says nothing about how bad photos are read."
PHOTOS = (
    "All papers are bad phone photos: crooked, small, out of focus and in poor light "
    "(`bad_photo.py`). A person can still read them, but OCR reads next to nothing."
)


def write_report(
    change: ChangeRequest,
    tried: Sequence[Tried],
    out: Path,
    today: date,
    config: str,
    *,
    bad_photos: bool = False,
) -> Path:
    name = change.change_request
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{today.isoformat()}-{name.lower()}" + ("-bad-photos" if bad_photos else "")
    stem += "" if config == OCR_ONLY else f"-{config}"
    lines = [
        *_header(name, today, config, bad_photos),
        *_scores(tried),
        *_claims(tried),
        *_working(tried),
    ]
    path = out / f"{stem}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _header(name: str, today: date, config: str, bad_photos: bool) -> list[str]:
    given = ["--bad-photos"] if bad_photos else []
    given += [] if config == OCR_ONLY else [f"--config {config}"]
    options = f' ARGS="{" ".join(given)}"' if given else ""
    reader = ": OCR alone reads the papers" if config == OCR_ONLY else ""
    return [
        f"# {name} on made-up claims{', badly photographed' if bad_photos else ''}, "
        f"{today.isoformat()}",
        "",
        f"The claims pack has no claim of 2027 and no same-day stay, so {name} is tried on made-up "
        f"claims (`evals/labels/{name.lower()}.yaml`), whose answers were worked out by hand "
        "first. Each is drawn as a bill, a discharge summary and an ID card, and goes through the "
        "worker's own stages twice. *Before* is without the rulesets that the change added, "
        f"*after* is with them. {PHOTOS if bad_photos else PRINTS}",
        "",
        f"Configuration `{config}`{reader}. Reproduce with `make eval-change{options}`.",
        "",
    ]


def _scores(tried: Sequence[Tried]) -> list[str]:
    before = _right([(one.before, one.case.expect) for one in tried])
    after = _right([(one.after, one.case.expect) for one in tried])
    of = f"/{len(tried)}"
    return [
        "## Scores",
        "",
        "| | Decision | Payable exact | Claim type |",
        "|---|---|---|---|",
        f"| Before | {before[0]}{of} | {before[1]}{of} | not said |",
        f"| After | {after[0]}{of} | {after[1]}{of} | {after[2]}{of} |",
        "",
    ]


def _right(answers: Sequence[tuple[Outcome | None, Expected]]) -> tuple[int, int, int]:
    """How many decisions, amounts and claim types are as they should be."""
    pairs = [(got, want) for got, want in answers if got is not None]
    return (
        sum(got.decision == want.decision for got, want in pairs),
        sum(got.payable == want.payable for got, want in pairs),
        sum(got.claim_type == want.claim_type for got, want in pairs),
    )


def _claims(tried: Sequence[Tried]) -> list[str]:
    rows = [
        "| Claim | What it tries | Admitted | Network | Should be | Before | After |",
        "|---|---|---|---|---|---|---|",
    ]
    for one in tried:
        case, want = one.case, one.case.expect
        should = f"{want.claim_type}, {want.decision}, {inr(want.payable)}"
        before = f"{one.before.decision}, {inr(one.before.payable)}" if one.before else NO_ANSWER
        rows.append(
            f"| {case.id} | {case.tries} | {case.admitted} | {NETWORK[case.network]} | {should} | "
            f"{before} | {'as it should be' if one.right else _got(one.after)} |"
        )
    return ["## Claims", "", *rows, ""]


def _got(outcome: Outcome | None) -> str:
    if outcome is None:
        return NO_ANSWER
    return f"**{outcome.claim_type}, {outcome.decision}, {inr(outcome.payable)}**"


def _working(tried: Sequence[Tried]) -> list[str]:
    lines = ["## How each answer was worked out, and the reasons given", ""]
    for one in tried:
        reasons = "; ".join(one.after.reasons) if one.after else NO_ANSWER
        lines.append(f"- **{one.case.id}**: {one.case.worked_out} Reasons given: *{reasons}*")
    return lines
