"""From what a model proposes to what an officer may read (ADR-0016).

A statement is shown when every quote it names is in its source and every number it has is in one of
those quotes. So the chat can repeat an amount, and cannot work one out. Whatever fails is left out,
and the officer is told so. When there is nothing to show, the words on the screen are ours.
"""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from claims_core.chat.numbers import numbers
from claims_core.chat.quotes import Quote, find
from claims_core.chat.sources import ClaimSources, Page, Passage, PassageKind


class Verdict(StrEnum):
    ANSWERED = "answered"
    PARTLY = "partly"  # the rest is not in the claim, or could not be proven
    NOT_FOUND = "not_found"
    DECLINED = "declined"  # it asks for a decision, for advice or about something else
    NOT_PROVEN = "not_proven"  # the model had an answer, and code did not find it in the claim


@dataclass(frozen=True)
class ProposedStatement:
    text: str
    quotes: tuple[tuple[str, str], ...]  # a source's label, and words copied from it


@dataclass(frozen=True)
class Proposal:
    """A model's answer, before it is checked."""

    verdict: Verdict
    statements: tuple[ProposedStatement, ...]
    model: str = ""  # for the record, with the version of the prompt
    prompt_version: str = ""


@dataclass(frozen=True)
class Exchange:
    """An earlier question on the claim and what was shown for it, so that "and why?" works."""

    question: str
    statements: tuple[str, ...]


@dataclass(frozen=True)
class Statement:
    text: str
    quotes: tuple[Quote, ...]


@dataclass(frozen=True)
class Answer:
    verdict: Verdict
    statements: tuple[Statement, ...] = ()
    clauses: tuple[Passage, ...] = ()  # those that the quoted working names, to be read with it
    left_out: int = 0  # statements that failed the check
    look_at: tuple[str, ...] = ()  # the pages those named, by page id


def prove(proposal: Proposal, sources: ClaimSources) -> Answer:
    shown: list[Statement] = []
    failed: list[ProposedStatement] = []
    for proposed in proposal.statements:
        statement = check(proposed, sources)
        if statement is None:
            failed.append(proposed)
        else:
            shown.append(statement)
    named = (sources.find(label) for proposed in failed for label, _ in proposed.quotes)
    look_at = dict.fromkeys(source.page_id for source in named if isinstance(source, Page))
    verdict = _verdict(proposal.verdict, any_shown=bool(shown), any_failed=bool(failed))
    clauses = _clauses_behind(shown, sources)
    return Answer(verdict, tuple(shown), clauses, len(failed), tuple(look_at))


def check(proposed: ProposedStatement, sources: ClaimSources) -> Statement | None:
    """The statement with its proof, or None when a quote or a number is not in the claim."""
    quotes: list[Quote] = []
    for label, words in proposed.quotes:
        source = sources.find(label)
        quote = find(source, words) if source else None
        if quote is None:
            return None
        quotes.append(quote)
    if not quotes or not numbers(proposed.text) <= _allowed(quotes):
        return None
    return Statement(proposed.text, tuple(quotes))


def _allowed(quotes: list[Quote]) -> set[Decimal]:
    """The numbers in the quotes, and those in the names of the clauses quoted ("clause 4.1")."""
    texts = [quote.words for quote in quotes]
    texts += [quote.source.label for quote in quotes if _kind(quote) is PassageKind.CLAUSE]
    return {number for text in texts for number in numbers(text)}


def _clauses_behind(shown: list[Statement], sources: ClaimSources) -> tuple[Passage, ...]:
    """The working says which clauses it applied, and code has their words. So the officer gets them
    whether or not the model quotes them."""
    quotes = [quote for statement in shown for quote in statement.quotes]
    working = " ".join(quote.words for quote in quotes if _kind(quote) is PassageKind.WORKING)
    quoted = {quote.source.label for quote in quotes}
    return tuple(c for c in sources.clauses_named(working) if c.label not in quoted)


def _kind(quote: Quote) -> PassageKind | None:
    """None: a page."""
    return None if isinstance(quote.source, Page) else quote.source.kind


def _verdict(said: Verdict, *, any_shown: bool, any_failed: bool) -> Verdict:
    if said is Verdict.DECLINED:
        return Verdict.DECLINED
    if any_shown:
        whole = said is Verdict.ANSWERED and not any_failed
        return Verdict.ANSWERED if whole else Verdict.PARTLY
    nothing_there = said is Verdict.NOT_FOUND and not any_failed
    return Verdict.NOT_FOUND if nothing_there else Verdict.NOT_PROVEN
