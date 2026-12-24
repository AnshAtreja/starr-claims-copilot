"""How the draft came about, in sentences that an answer can quote.

The rules keep every step with its clause and its amounts. Written out here, by code, they let the
chat explain an amount without working anything out: every sum, count of days and end of a waiting
period that an officer may ask for has to be in one of these sentences.

An officer sees a sentence alone, as the proof of an answer. So each has to be true alone: on a
claim that a clause rules out, no sentence calls an amount payable without saying so.
"""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import NamedTuple

from claims_core.adjudication import Adjudication, FindingKind, LineResult, Step
from claims_core.checks import QUERY_TEXT, Problem
from claims_core.contract import Decision
from claims_core.decision import cited
from claims_core.deductions import deductions
from claims_core.engine import LINE_TOTAL
from claims_core.member import Member
from claims_core.normalise import parse_amount, parse_date
from claims_core.policy import Ruleset, inr, percent_text
from claims_core.rules import rounding
from claims_core.screening import add_months
from claims_core.signals import CLAUSE, Signal

_AMOUNTS = frozenset({"sum_insured", "total_billed"})
_NAMES = {"icd10": "ICD-10 code", "day_care": "Day care"}
_FINDINGS = {
    FindingKind.CLAIM_TYPE: "Claim type",
    FindingKind.REJECT: "Not payable",
    FindingKind.OFFICER: "Left for an officer",
    FindingKind.NOTE: "Note",
}


@dataclass(frozen=True)
class Fact:
    """One value for the claim, and which documents say so."""

    name: str
    value: str | None
    reason: str


@dataclass(frozen=True)
class DraftRecord:
    """The draft, and all it was worked out from."""

    decision: Decision
    payable: Decimal
    reasons: tuple[str, ...]
    facts: tuple[Fact, ...]
    problems: tuple[Problem, ...] = ()
    signals: tuple[Signal, ...] = ()
    # None when no ruleset fits the claim's plan: then nothing was worked out.
    ruleset: Ruleset | None = None
    member: Member | None = None
    adjudication: Adjudication | None = None

    def day(self, name: str) -> date | None:
        value = next((fact.value for fact in self.facts if fact.name == name), None)
        return parse_date(value) if value else None


def describe(draft: DraftRecord) -> tuple[str, ...]:
    return tuple(sentence for part in _PARTS for sentence in part(draft))


def _decision(draft: DraftRecord) -> Iterator[str]:
    decision, adjudication = f"The draft decision is {draft.decision.value}", draft.adjudication
    if adjudication is None:
        yield f"{decision}: no amount was worked out."
    elif draft.decision is Decision.QUERY:
        yield (
            f"{decision}: something is left for an officer to settle. If that changes nothing, "
            f"{inr(draft.payable)} of the {inr(adjudication.billed)} billed would be payable."
        )
    else:
        missing = adjudication.billed - draft.payable
        not_paid = f", so {inr(missing)} is not paid" if missing else ""
        yield (
            f"{decision}: {inr(draft.payable)} is payable of {inr(adjudication.billed)} billed"
            f"{not_paid}."
        )
        yield from _approved_or_partial(draft, is_cut=bool(missing))
    yield f"Reasons for the draft decision: {'; '.join(draft.reasons)}."
    if adjudication is not None:
        yield from _taken_off(adjudication)


def _approved_or_partial(draft: DraftRecord, *, is_cut: bool) -> Iterator[str]:
    if draft.ruleset is None or not is_cut:
        return
    share = f"{draft.ruleset.decision.approve_min_percent}% of the bill"
    if draft.decision is Decision.APPROVE:
        yield f"At least {share} is payable, so the claim is approved and not partial."
    elif draft.decision is Decision.PARTIAL:
        yield f"Less than {share} is payable, so the claim is partial and not approved."


class _Cut(NamedTuple):
    """An amount that a rule took off a line or off the whole claim."""

    amount: Decimal
    what: str
    clause: str | None


def _taken_off(adjudication: Adjudication) -> Iterator[str]:
    """Why less is paid than was billed: all of it in one sentence, then the clauses that made
    several of the cuts."""
    cuts = tuple(_cuts(adjudication))
    listed = ", ".join(cited(cut.what, cut.clause) for cut in cuts)
    if refused := _refused_by(adjudication):
        after = f", after {listed}" if cuts else ""
        payable = inr(adjudication.payable)
        yield f"If {refused} did not rule the claim out, {payable} would be payable{after}."
        return
    if cuts:
        in_all = f"{_sum(cuts)} off: " if len(cuts) > 1 else ""
        yield f"The rules take {in_all}{listed}."
    for clause in dict.fromkeys(cut.clause for cut in cuts if cut.clause):
        own = [cut for cut in cuts if cut.clause == clause]
        if 1 < len(own) < len(cuts):
            yield f"Clause {clause} takes {_sum(own)} off: {', '.join(cut.what for cut in own)}."


def _cuts(adjudication: Adjudication) -> Iterator[_Cut]:
    """Paise that a line loses or gains by rounding alone are no cut."""
    for line in adjudication.lines:
        for taken in deductions([line.steps], ()):
            if taken.rule_id != rounding.RULE_ID:
                what = f"{inr(taken.amount)} off {line.line.line.description}"
                yield _Cut(taken.amount, what, taken.clause_id)
    notes = {step.rule_id: step.note for step in reversed(adjudication.steps)}
    for taken in deductions((), adjudication.steps):
        what = f"{inr(taken.amount)} off: {notes[taken.rule_id]}"
        yield _Cut(taken.amount, what, taken.clause_id)


def _sum(cuts: Iterable[_Cut]) -> str:
    return inr(sum((cut.amount for cut in cuts), Decimal(0)))


def _refused_by(adjudication: Adjudication) -> str:
    """The clauses by which nothing is payable, whatever the other rules would leave."""
    refused = [f.clause_id for f in adjudication.findings if f.kind is FindingKind.REJECT]
    return " and ".join(f"clause {clause}" for clause in refused)


def _facts(draft: DraftRecord) -> Iterator[str]:
    for fact in draft.facts:
        name = _NAMES.get(fact.name, fact.name.replace("_", " ").capitalize())
        amount = parse_amount(fact.value) if fact.value and fact.name in _AMOUNTS else None
        value = inr(amount) if amount is not None else fact.value
        yield f"{name}: {value}, {fact.reason}." if value else f"{name}: {fact.reason}."
    admitted, discharged = draft.day("admission_date"), draft.day("discharge_date")
    if admitted and discharged and discharged >= admitted:
        days = (discharged - admitted).days
        yield f"Length of stay: {days} days, from {admitted} to {discharged}."


def _member(draft: DraftRecord) -> Iterator[str]:
    member = draft.member
    if member is None:
        return
    source = member.sources.get
    yield f"Plan used for the draft: {member.plan}, from: {source('plan')}."
    yield f"Sum insured used: {inr(member.sum_insured)}, from: {source('sum_insured')}."
    yield f"Age at admission used: {member.age_at_admission}, from: {source('age')}."
    if member.first_policy_start is not None:
        yield f"First policy start: {member.first_policy_start}, from: core."
    yield from (_sentence(note) for note in member.notes)


def _waiting(draft: DraftRecord) -> Iterator[str]:
    start = draft.member.first_policy_start if draft.member else None
    admitted = draft.day("admission_date")
    if draft.ruleset is None or start is None or admitted is None:
        return
    first, listed = draft.ruleset.initial_waiting_period, draft.ruleset.specific_waiting_period
    for clause, length, end in (
        (first.clause, f"{first.days} days", start + timedelta(days=first.days)),
        (listed.clause, f"{listed.months} months", add_months(start, listed.months)),
    ):
        where = "inside" if admitted < end else "outside"
        yield (
            f"Clause {clause}: the waiting period of {length} from the first policy start on "
            f"{start} ends on {end}, and the admission on {admitted} is {where} it."
        )


def _co_pay_age(draft: DraftRecord) -> Iterator[str]:
    rule = draft.ruleset.co_pay if draft.ruleset else None
    age = draft.member.age_at_admission if draft.member else None
    if rule is not None and rule.from_age is not None and age is not None:
        yield (
            f"Clause {rule.clause}: the co-pay of {percent_text(rule.percent)} is for members aged "
            f"{rule.from_age} or more at admission, and this one is {age}."
        )


def _lines(draft: DraftRecord) -> Iterator[str]:
    if draft.adjudication is None:
        return
    for line in draft.adjudication.lines:
        if _refused_by(draft.adjudication):
            yield f"{line.line.line.description}: billed {inr(line.line.line.amount)}."
        else:
            yield " ".join((_line(line), *(_step(step) for step in line.steps)))


def _line(result: LineResult) -> str:
    line = result.line
    text = f"{line.line.description}: billed {inr(line.line.amount)}, payable {inr(result.payable)}"
    return f"{text}." if line.category else f"{text}, and an officer has to place it."


def _step(step: Step) -> str:
    return f"Clause {step.clause_id}: {step.note}." if step.clause_id else _sentence(step.note)


def _sentence(note: str) -> str:
    return f"{note[:1].upper()}{note[1:]}."


def _totals(draft: DraftRecord) -> Iterator[str]:
    adjudication = draft.adjudication
    if adjudication is None or _refused_by(adjudication):
        return
    for step in adjudication.steps:
        if step.rule_id == LINE_TOTAL:
            yield f"The payable amounts of the bill lines add up to {inr(step.after)}."
        elif step.before != step.after:
            yield f"{_step(step)} {inr(step.before)} becomes {inr(step.after)}."
        else:
            yield _step(step)


def _findings(draft: DraftRecord) -> Iterator[str]:
    for finding in draft.adjudication.findings if draft.adjudication else ():
        yield _titled(_FINDINGS[finding.kind], finding.clause_id, finding.text)


def _doubts(draft: DraftRecord) -> Iterator[str]:
    """What the documents leave for an officer, with what it rests on. A flag that confirms a
    problem is about the same thing, so that is said once."""
    left, flagged = _FINDINGS[FindingKind.OFFICER], {signal.reason for signal in draft.signals}
    for signal in draft.signals:
        evidence = "; ".join(f"{item.label}: {item.value}" for item in signal.evidence)
        text = f"{signal.reason} (flag {signal.code.value}). Evidence: {evidence}"
        yield _titled(left, CLAUSE, text)
    for problem in draft.problems:
        text, clause = QUERY_TEXT[problem.code]
        if text not in flagged:
            yield _titled(left, clause, f"{text}: {problem.detail}")


def _titled(title: str, clause: str | None, text: str) -> str:
    return f"{title}, clause {clause}: {text}." if clause else f"{title}: {text}."


_PARTS: tuple[Callable[[DraftRecord], Iterator[str]], ...] = (
    _decision, _facts, _member, _waiting, _co_pay_age, _lines, _totals, _findings, _doubts,
)  # fmt: skip
