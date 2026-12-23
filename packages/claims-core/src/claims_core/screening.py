"""Which clause questions a claim raises, answered from the wording table where it can be.

Waiting periods matter only for a young policy, so clauses 3.1 and 3.2 are asked about only when
the first policy start date is known and the admission falls inside the period. Clause 5.2 is
asked about only when the table spots a hint. Once the table finds a condition that clause 3.2
rejects, nothing else can change the outcome. Everything else costs no model call.
"""

import calendar
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta

from claims_core.adjudication import ClauseAnswer, Question, Stay, Treatment
from claims_core.member import Member
from claims_core.policy import Citation, Ruleset
from claims_core.terms import TermTable

ACCIDENT_QUOTE = "This does not apply to accidents"


@dataclass(frozen=True)
class Screening:
    answers: Mapping[Question, ClauseAnswer] = field(default_factory=dict)  # settled by the table
    to_ask: tuple[Question, ...] = ()  # need the clause interpreter
    hints: Mapping[Question, str] = field(default_factory=dict)  # what made us ask


def add_months(day: date, months: int) -> date:
    """The same day `months` later, or the month's last day if it is shorter (31 Jan -> 28 Feb)."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def in_specific_wait(member: Member, stay: Stay, ruleset: Ruleset) -> bool:
    start, admitted = member.first_policy_start, stay.admission
    months = ruleset.specific_waiting_period.months
    return start is not None and admitted is not None and admitted < add_months(start, months)


def in_initial_wait(member: Member, stay: Stay, ruleset: Ruleset) -> bool:
    start, admitted = member.first_policy_start, stay.admission
    days = ruleset.initial_waiting_period.days
    return start is not None and admitted is not None and admitted < start + timedelta(days=days)


def screen(
    treatment: Treatment, member: Member, stay: Stay, ruleset: Ruleset, terms: TermTable
) -> Screening:
    answers: dict[Question, ClauseAnswer] = {}
    to_ask: list[Question] = []
    hints: dict[Question, str] = {}
    texts, icd = treatment.texts(), treatment.icd10
    if in_specific_wait(member, stay, ruleset):
        rule = ruleset.specific_waiting_period
        listed = [
            c for c in rule.conditions if c in terms.conditions
            and terms.conditions[c].found_in(texts, icd)
        ]  # fmt: skip
        if listed:
            citation = Citation(rule.clause, listed[0])
            question = Question.LISTED_CONDITION
            answers[question] = ClauseAnswer(question, True, listed[0], citation=citation)
        else:
            to_ask.append(Question.LISTED_CONDITION)
    if in_initial_wait(member, stay, ruleset):
        if terms.accident_hints.found_in(texts, icd):
            citation = Citation(ruleset.initial_waiting_period.clause, ACCIDENT_QUOTE)
            answers[Question.ACCIDENT] = ClauseAnswer(Question.ACCIDENT, True, citation=citation)
        else:
            to_ask.append(Question.ACCIDENT)
    for item, hint in terms.exclusion_hints.items():
        if item in ruleset.exclusions.items and hint.found_in((*texts, treatment.hospital), icd):
            to_ask.append(Question.EXCLUSION)
            hints[Question.EXCLUSION] = item
            break
    waiting = answers.get(Question.LISTED_CONDITION)
    if waiting is not None and waiting.applies:
        note = f"not asked: clause {ruleset.specific_waiting_period.clause} rejects the claim"
        for question in to_ask:
            answers[question] = ClauseAnswer(
                question, None, hints.get(question), source="not asked", note=note
            )
        return Screening(answers)
    return Screening(answers, tuple(to_ask), hints)
