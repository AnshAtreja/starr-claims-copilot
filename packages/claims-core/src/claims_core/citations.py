"""Model answers are proposals until their citation checks out (AGENTS.md rule 3).

A model may place a bill line in a category or answer a clause question, but it must name the
clause and quote it. Code then checks the quote is in that clause's text, names what it claims
(the listed item, the category's words), and is confident enough. An answer that fails any check
never changes an amount: the line or question goes to an officer, with the reason.
"""

from dataclasses import dataclass

from claims_core.adjudication import BillLine, ClauseAnswer, PricedLine, Question
from claims_core.categories import LineCategory
from claims_core.policy import Citation, Ruleset
from claims_core.terms import TermTable
from claims_core.unanswered import NO_ANSWER

MIN_CONFIDENCE = 0.7


@dataclass(frozen=True)
class LineProposal:
    """A model's category for one bill line, before it is checked."""

    category: str
    item: str | None
    clause_id: str
    quote: str
    confidence: float


@dataclass(frozen=True)
class AnswerProposal:
    """A model's answer to a clause question, before it is checked."""

    applies: bool
    item: str | None
    clause_id: str
    quote: str
    confidence: float


def fold(text: str) -> str:
    """Comparison form: case and spacing ignored, typographic quotes made plain."""
    plain = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"')
    return " ".join(plain.replace("\u201d", '"').casefold().split())


def quote_in_clause(ruleset: Ruleset, clause_id: str, quote: str) -> bool:
    text = ruleset.clauses.get(clause_id)
    return text is not None and len(fold(quote)) >= 3 and fold(quote) in fold(text)


def price_by_table(line: BillLine, terms: TermTable, ruleset: Ruleset) -> PricedLine | None:
    """The line's category from the wording table, citing the clause words that cover it."""
    entry = terms.bill_line(line.description)
    if entry is None:
        return None
    citation = ruleset.citation(entry.category, entry.item)
    return PricedLine(line, entry.category, entry.item, "wording table", citation)


def verify_line(line: BillLine, proposal: LineProposal | None, ruleset: Ruleset) -> PricedLine:
    if proposal is None:
        return PricedLine(line, None, source="unresolved", note="no table entry, no model answer")
    try:
        category = LineCategory(proposal.category)
    except ValueError:
        note = f"the model named an unknown category {proposal.category!r}"
        return PricedLine(line, None, source="model (not verified)", note=note)
    item = proposal.item if category is LineCategory.NON_PAYABLE else None
    listed = _as_listed(item, ruleset.non_payable.items)
    expected = ruleset.citation(category, item)
    problems = _citation_problems(ruleset, proposal.clause_id, proposal.quote, expected)
    if category is LineCategory.NON_PAYABLE and listed is None:
        problems.append(f"{item!r} is not a clause {ruleset.non_payable.clause} item")
    if proposal.confidence < MIN_CONFIDENCE:
        problems.append(f"confidence {proposal.confidence:.2f} is below {MIN_CONFIDENCE}")
    citation = Citation(proposal.clause_id, proposal.quote)
    if problems:
        return PricedLine(line, None, item, "model (not verified)", citation, "; ".join(problems))
    return PricedLine(line, category, listed, "model (verified)", citation)


def expected_clause(question: Question, ruleset: Ruleset) -> str:
    return {
        Question.LISTED_CONDITION: ruleset.specific_waiting_period.clause,
        Question.ACCIDENT: ruleset.initial_waiting_period.clause,
        Question.EXCLUSION: ruleset.exclusions.clause,
    }[question]


def verify_answer(
    question: Question, proposal: AnswerProposal | None, ruleset: Ruleset
) -> ClauseAnswer:
    if proposal is None:
        return ClauseAnswer(question, None, source="no answer", note=NO_ANSWER)
    clause = expected_clause(question, ruleset)
    problems = _citation_problems(ruleset, proposal.clause_id, proposal.quote, None)
    if proposal.clause_id != clause:
        problems.append(f"cites clause {proposal.clause_id}, not {clause}")
    allowed = {
        Question.LISTED_CONDITION: ruleset.specific_waiting_period.conditions,
        Question.EXCLUSION: ruleset.exclusions.items,
    }.get(question)
    listed = _as_listed(proposal.item, allowed or ())
    if proposal.applies and allowed is not None:
        if listed is None:
            problems.append(f"{proposal.item!r} is not listed in clause {clause}")
        elif fold(listed) not in fold(proposal.quote):
            problems.append("the quote does not contain the item it names")
    if proposal.confidence < MIN_CONFIDENCE:
        problems.append(f"confidence {proposal.confidence:.2f} is below {MIN_CONFIDENCE}")
    citation = Citation(proposal.clause_id, proposal.quote)
    if problems:
        note = "; ".join(problems)
        return ClauseAnswer(question, None, proposal.item, "model (not verified)", citation, note)
    item = listed if proposal.applies else None
    return ClauseAnswer(question, proposal.applies, item, "model (verified)", citation)


def _citation_problems(
    ruleset: Ruleset, clause_id: str, quote: str, expected: Citation | None
) -> list[str]:
    problems: list[str] = []
    if not quote_in_clause(ruleset, clause_id, quote):
        problems.append(f"the quote is not in clause {clause_id}")
    if expected is not None:
        if clause_id != expected.clause_id:
            problems.append(f"cites clause {clause_id}, not {expected.clause_id}")
        elif fold(expected.quote) not in fold(quote):
            problems.append(f"the quote does not contain {expected.quote!r}")
    return problems


def _as_listed(item: str | None, allowed: tuple[str, ...]) -> str | None:
    """The item in the policy's own words, by which the rules know it; None if it is not listed."""
    return next((a for a in allowed if item is not None and fold(a) == fold(item)), None)
