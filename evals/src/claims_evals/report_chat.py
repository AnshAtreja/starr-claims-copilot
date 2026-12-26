"""The report on the chat, asked questions whose answers are known (chat.py)."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from statistics import median

from claims_core.chat.answer import Answer
from claims_core.chat.quotes import Quote, Standing
from claims_evals.chat_cases import Question, Score, origin, score
from claims_evals.results import NOT_TRIED
from claims_infra.llm.gateway import LlmCall

SCORES = (*Score, NOT_TRIED)


@dataclass(frozen=True)
class Asked:
    claim_id: str
    question: Question
    answer: Answer | None  # what the officer would see; None: nothing, and `note` says why
    note: str
    calls: tuple[LlmCall, ...]

    @property
    def score(self) -> str:
        return score(self.question, self.answer) if self.answer else NOT_TRIED


def write_report(
    asked: Sequence[Asked], out: Path, today: date, questions: str, config: str, usd_inr: Decimal
) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    models = sorted(
        {f"{call.model}, prompt {call.prompt_version}" for one in asked for call in one.calls}
    )
    stem = f"{today.isoformat()}-{questions}"
    if config != "default":
        stem += f"-{config.rpartition(':')[2]}"
    lines = [
        *_header(today, questions, config, models, usd_inr), *_scores(asked, usd_inr),
        *_questions(asked), *_shown(asked),
    ]  # fmt: skip
    path = out / f"{stem}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _header(
    today: date, questions: str, config: str, models: Sequence[str], usd_inr: Decimal
) -> list[str]:
    chosen = [("questions", questions, "chat"), ("config", config, "default")]
    options = " ".join(f"--{name} {value}" for name, value, usual in chosen if value != usual)
    command = f'make eval-chat ARGS="{options}"' if options else "make eval-chat"
    return [
        f"# The chat, asked questions with known answers, {today.isoformat()}",
        "",
        f"The claims in `evals/labels/{questions}.yaml` are made up. Each is drawn as papers, read "
        "by OCR alone and worked out by the worker's own stages. The questions go through the "
        "prompt, the gateway and the check that an officer's question goes through (ADR-0016). The "
        "right answers were written down by hand before any model was asked, and code compares "
        "them with what an officer would see.",
        "",
        "*Right*: the verdict, the numbers and words, and the sources are as they should be. "
        "*Incomplete*: nothing on the screen misleads, but something is missing. *Wrong*: the "
        "screen says something it must not.",
        "",
        f"Model: {'; '.join(models) or 'none'}. Reproduce with `{command}`. Cost "
        f"converts at ₹{usd_inr} per US dollar and is the live price of every call, including "
        "replays from the cache.",
        "",
    ]


def _scores(asked: Sequence[Asked], usd_inr: Decimal) -> list[str]:
    counts = Counter(one.score for one in asked)
    answers = [one.answer for one in asked if one.answer]
    shown = sum(len(answer.statements) for answer in answers)
    left_out = sum(answer.left_out for answer in answers)
    quotes = [quote for answer in answers for s in answer.statements for quote in s.quotes]
    compare = sum(quote.standing is Standing.COMPARE for quote in quotes)
    lines = [
        "## Scores",
        "",
        f"| Questions | {' | '.join(name.capitalize() for name in SCORES)} |",
        "|---|" + "---|" * len(SCORES),
        f"| {len(asked)} | {' | '.join(str(counts[name]) for name in SCORES)} |",
        "",
        f"- Statements: the model wrote {shown + left_out}, of which {shown} are shown and "
        f"{left_out} were left out, because a quote or a number was not in its source.",
        f"- Quotes shown: {len(quotes)}, of which {compare} ask the officer to compare them with "
        "the page.",
    ]
    if answered := [one.calls for one in asked if one.calls]:
        spent = sum((call.cost_usd for calls in answered for call in calls), Decimal(0))
        waits = [sum(call.latency_ms for call in calls) / 1000 for calls in answered]
        lines += [
            f"- Cost: ₹{spent * usd_inr / len(answered):.2f} a question.",
            f"- Time for the model's reply: {median(waits):.1f} s for the question in the middle, "
            f"{max(waits):.1f} s at most.",
        ]
    return [*lines, ""]


def _questions(asked: Sequence[Asked]) -> list[str]:
    rows = ["| Claim | Question | What it tries | Verdict | Score |", "|---|---|---|---|---|"]
    for one in asked:
        verdict = one.answer.verdict.value.replace("_", " ") if one.answer else one.note
        mark = one.score if one.score == Score.RIGHT else f"**{one.score}**"
        rows.append(
            f"| {one.claim_id} | {one.question.ask} | {one.question.tries} | {verdict} | {mark} |"
        )
    return ["## Questions", "", *rows, ""]


def _shown(asked: Sequence[Asked]) -> list[str]:
    lines = ["## What an officer would see", ""]
    for one in asked:
        lines.append(f"**{one.claim_id}: {one.question.ask}**")
        lines.append("")
        for statement in one.answer.statements if one.answer else ():
            lines.append(f"- {statement.text}")
            lines += [f"  - {_quote(quote)}" for quote in statement.quotes]
        if one.answer and one.answer.clauses:
            named = ", ".join(clause.label for clause in one.answer.clauses)
            lines.append(f"- *to open: clause {named}*")
        for part in one.answer.leaves if one.answer else ():
            why = part.why.value.replace("_", " ")
            lines.append(f"- *left open, {why}: “{part.words}”*")
        if one.answer and one.answer.left_out:
            lines.append(f"- *{one.answer.left_out} left out*")
        if one.answer and not one.answer.statements:
            lines.append(f"- *{one.answer.verdict.value.replace('_', ' ')}*")
        if one.note:
            lines.append(f"- *{one.note}*")
        lines.append("")
    return lines[:-1]


def _quote(quote: Quote) -> str:
    compare = " *(to compare)*" if quote.standing is Standing.COMPARE else ""
    return f"{origin(quote).replace('_', ' ')}: “{quote.words}”{compare}"
