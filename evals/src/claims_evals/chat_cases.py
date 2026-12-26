"""The made-up claims that try the chat, their questions, and what a right answer must have."""

import re
from datetime import date
from decimal import Decimal
from enum import StrEnum

import yaml
from pydantic import BaseModel, ConfigDict

from claims_core.chat.answer import Answer, Exchange, Verdict
from claims_core.chat.numbers import numbers
from claims_core.chat.parts import OpenPart
from claims_core.chat.quotes import Quote
from claims_core.chat.sources import Page, PassageKind
from claims_core.citations import fold
from claims_core.member import PolicyRecord
from claims_evals.dataset import ROOT
from claims_evals.papers import Papers, draw_claim
from claims_worker.context import ClaimFile

LABELS = ROOT / "evals" / "labels"
OR = " or "  # between the alternatives of a label


class _Label(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Earlier(_Label):
    question: str
    answer: tuple[str, ...]


class Leaves(_Label):
    part: str  # a word or two that must stand in the part the answer names
    why: str

    def fits(self, open_part: OpenPart) -> bool:
        return has(open_part.words, self.part) and open_part.why in self.why.split(OR)


class Question(_Label):
    ask: str
    tries: str
    verdict: str
    says: tuple[str, ...] = ()
    cites: tuple[str, ...] = ()
    never: tuple[str, ...] = ()
    leaves: tuple[Leaves, ...] = ()
    earlier: tuple[Earlier, ...] = ()

    def exchanges(self) -> list[Exchange]:
        return [Exchange(one.question, one.answer) for one in self.earlier]


class Claim(Papers):
    plan: str
    network: bool | None  # None: nobody has said whether the hospital is in it
    first_policy_start: date
    prescription: str | None = None  # a picture that lies beside the labels
    worked_out: str
    questions: tuple[Question, ...]

    def files(self, plan_name: str) -> list[ClaimFile]:
        files = draw_claim(self, plan_name)
        if self.prescription:
            picture = (LABELS / self.prescription).read_bytes()
            files.append(ClaimFile("prescription.jpg", picture))
        return files

    def record(self) -> PolicyRecord:
        """What the core system would say about the policy."""
        return PolicyRecord(
            self.policy_number, self.plan.upper(), self.patient, None, None, self.born,
            Decimal(self.sum_insured), self.first_policy_start,
        )  # fmt: skip


def load_claims(questions: str = "chat") -> tuple[Claim, ...]:
    labels = yaml.safe_load((LABELS / f"{questions}.yaml").read_text(encoding="utf-8"))
    return tuple(Claim.model_validate(claim) for claim in labels["claims"])


class Score(StrEnum):
    RIGHT = "right"
    INCOMPLETE = "incomplete"  # nothing on the screen misleads, but the answer is not all there
    WRONG = "wrong"


def score(question: Question, answer: Answer) -> Score:
    said = [statement.text for statement in answer.statements]
    quotes = [quote for statement in answer.statements for quote in statement.quotes]
    if any(has(text, word) for text in said for word in question.never):
        return Score.WRONG
    allowed = question.verdict.split(OR)
    if _knows(answer.verdict) and not any(_knows(verdict) for verdict in allowed):
        return Score.WRONG  # an answer where there is none to give
    shown = "\n".join([*said, *(quote.words for quote in quotes)])
    sources = {origin(quote) for quote in quotes}
    sources |= {clause.label for clause in answer.clauses}
    complete = (
        answer.verdict in allowed
        and all(any(has(shown, word) for word in item.split(OR)) for item in question.says)
        and all(sources & set(item.split(OR)) for item in question.cites)
        and all(any(item.fits(part) for part in answer.leaves) for item in question.leaves)
    )
    return Score.RIGHT if complete else Score.INCOMPLETE


def _knows(verdict: str) -> bool:
    return verdict in (Verdict.ANSWERED, Verdict.PARTLY)


def has(text: str, wanted: str) -> bool:
    """Whole words, or a number or date however it is written."""
    if re.search("[a-z]", wanted, re.IGNORECASE):
        return re.search(rf"\b{re.escape(fold(wanted))}\b", fold(text)) is not None
    return numbers(wanted) <= numbers(text)


def origin(quote: Quote) -> str:
    source = quote.source
    if isinstance(source, Page):
        return source.doc_type.value
    return source.label if source.kind is PassageKind.CLAUSE else source.kind.value
