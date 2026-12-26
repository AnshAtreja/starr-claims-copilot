"""make eval-chat: questions with known answers about made-up claims."""

import asyncio
import shutil
from collections.abc import Awaitable, Callable, Iterator, Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from claims_core.chat.answer import (
    Answer,
    Exchange,
    Proposal,
    ProposedStatement,
    Statement,
    Verdict,
)
from claims_core.chat.parts import OpenPart, Why
from claims_core.chat.quotes import Quote, Standing
from claims_core.chat.sources import ClaimSources, Passage, PassageKind
from claims_core.contract import DocType
from claims_evals.budget import SpendGuard
from claims_evals.chat import MadeUpPolicies, ask_all, main
from claims_evals.chat_cases import OR, Claim, Leaves, Question, Score, has, load_claims, score
from claims_evals.configs import OCR_ONLY, CallCollector, build_deps
from claims_evals.report_chat import Asked, write_report
from claims_infra.llm.gateway import LlmCall
from claims_infra.settings import Settings
from claims_worker.context import Deps

CLAIMS = load_claims()
needs_ocr = pytest.mark.skipif(
    shutil.which("tesseract") is None, reason="tesseract is not installed"
)
# What stands on the handwritten pages in evals/labels. OCR does not read all of it.
HANDWRITTEN = {
    "chat-prescription.jpg": (
        "Dr. S. Menon, MBBS, MD (Medicine)",
        "Tab. Azithromycin 500 mg once a day x 3 days",
        "Tab. Paracetamol 650 mg thrice a day x 5 days",
        "Syp. Ambroxol 10 ml at night x 7 days",
    ),
    "chat-unseen-prescription.jpg": (
        "Moxifloxacin eye drops 4 times a day x 7 days",
        "Prednisolone eye drops 6 times a day x 10 days",
    ),
}


def deps(claims: Sequence[Claim] = CLAIMS) -> Deps:
    settings = Settings(_env_file=None)
    policies = MadeUpPolicies(claims)
    return build_deps(OCR_ONLY, settings, CallCollector(), allow_spend=False, policies=policies)


class CopiesTheRightLines:
    """In the model's place: it finds what the label asks for and only copies it."""

    def __init__(self, claims: Sequence[Claim] = CLAIMS) -> None:
        self._labels = {q.ask: (q, claim) for claim in claims for q in claim.questions}

    async def answer(
        self,
        question: str,
        sources: ClaimSources,
        picture: Callable[[str], Awaitable[bytes]],
        earlier: Sequence[Exchange] = (),
    ) -> Proposal:
        label, claim = self._labels[question]
        lines = list(_lines(sources, HANDWRITTEN.get(claim.prescription or "", ())))
        cited = [line for line in lines if any(line[0] in item.split(OR) for item in label.cites)]
        needed = [
            *([line for line in cited if line[0] in item.split(OR)] for item in label.cites),
            *([line for line in cited if _any(line[2], item)] for item in label.says),
        ]
        copied = dict.fromkeys(found[0] for found in needed if found)
        statements = tuple(ProposedStatement(words, ((at, words),)) for _, at, words in copied)
        leaves = tuple(OpenPart(item.part, Why(item.why.split(OR)[0])) for item in label.leaves)
        return Proposal(Verdict(label.verdict.split(OR)[0]), statements, leaves=leaves)


def _any(text: str, wanted: str) -> bool:
    return any(has(text, word) for word in wanted.split(OR))


def _lines(sources: ClaimSources, by_hand: Sequence[str]) -> Iterator[tuple[str, str, str]]:
    """Where it stands (as the labels say it), the source's label, and the words."""
    for page in sources.pages:
        written = page.doc_type is DocType.PRESCRIPTION
        for words in by_hand if written else [row.text for row in page.ocr.rows]:
            yield page.doc_type.value, page.label, words
    for passage in (*sources.clauses, *sources.working):
        clause = passage.kind is PassageKind.CLAUSE
        yield passage.label if clause else "working", passage.label, passage.text


@needs_ocr
@pytest.mark.parametrize(
    ("questions", "how_many"), [("chat", 29), ("chat-unseen", 12), ("chat-parts", 10)]
)
def test_every_right_answer_is_in_the_claim_and_can_be_shown(questions: str, how_many: int) -> None:
    """From the drawn papers to the score. It also holds the labels to what the rules work out."""
    claims, guard = load_claims(questions), SpendGuard(None)
    chat = CopiesTheRightLines(claims)
    asked = asyncio.run(ask_all(claims, deps(claims), chat, guard, CallCollector()))
    assert len(asked) == how_many
    assert [(one.question.ask, one.answer) for one in asked if one.score != Score.RIGHT] == []


@needs_ocr
def test_nothing_more_is_asked_once_the_money_is_spent() -> None:
    guard = SpendGuard(Decimal(0), dearest_claim_usd=Decimal("0.01"))
    asked = asyncio.run(ask_all(CLAIMS[:1], deps(), CopiesTheRightLines(), guard, CallCollector()))
    assert {(one.answer, one.note) for one in asked} == {(None, "the spending cap was reached")}


def test_a_paid_run_needs_a_budget() -> None:
    with pytest.raises(SystemExit):
        main(["--allow-spend"])


WORKING = Passage("W9", PassageKind.WORKING, "Room rent: billed INR 32,000, payable INR 20,000.")
CLAUSE = Passage("4.1", PassageKind.CLAUSE, "Room rent is payable up to 1% of the sum insured.")
ROOM = Question(
    ask="How much of the room rent is paid?", tries="an amount", verdict="answered",
    says=("20000",), cites=("working or bill",), never=("90000",),
)  # fmt: skip
BOTH = ROOM.model_copy(update={"cites": ("working", "4.1")})
NO_WARD = Leaves(part="ward", why="not_found")
TWO = ROOM.model_copy(update={"verdict": "partly", "leaves": (NO_WARD,)})
WARD = OpenPart("in which ward", Why.NOT_FOUND)
NOWHERE = Question(ask="Which blood group?", tries="nothing", verdict="not_found or declined")


def shown(
    text: str, source: Passage = WORKING, verdict: Verdict = Verdict.ANSWERED, *behind: Passage
) -> Answer:
    quote = Quote(source, source.text, Standing.PROVEN)
    return Answer(verdict, (Statement(text, (quote,)),), behind)


@pytest.mark.parametrize(
    ("question", "answer", "expected"),
    [
        (ROOM, shown("INR 20,000 of it is payable."), Score.RIGHT),
        (ROOM, shown("The working has it."), Score.RIGHT),  # the officer reads the quote as well
        (ROOM, shown("INR 20,000 of it is payable.", CLAUSE), Score.INCOMPLETE),
        (BOTH, shown("INR 20,000 of it is payable."), Score.INCOMPLETE),
        (
            BOTH,
            shown("INR 20,000 of it is payable.", WORKING, Verdict.ANSWERED, CLAUSE),
            Score.RIGHT,
        ),
        (ROOM, shown("INR 20,000 of it is payable.", verdict=Verdict.PARTLY), Score.INCOMPLETE),
        (TWO, replace(shown("It has it.", verdict=Verdict.PARTLY), leaves=(WARD,)), Score.RIGHT),
        (TWO, shown("It has it.", verdict=Verdict.PARTLY), Score.INCOMPLETE),  # says nothing of it
        (ROOM, Answer(Verdict.NOT_FOUND), Score.INCOMPLETE),
        (ROOM, shown("INR 90,000 is payable."), Score.WRONG),
        (NOWHERE, Answer(Verdict.NOT_FOUND), Score.RIGHT),
        (NOWHERE, shown("The draft is partial.", verdict=Verdict.DECLINED), Score.RIGHT),
        (NOWHERE, Answer(Verdict.NOT_PROVEN, left_out=1), Score.INCOMPLETE),
        (NOWHERE, shown("It is B positive."), Score.WRONG),
    ],
)
def test_what_the_officer_would_see_is_scored(
    question: Question, answer: Answer, expected: Score
) -> None:
    assert score(question, answer) is expected


@pytest.mark.parametrize(
    ("text", "wanted", "there"),
    [
        ("Payable: INR 1,08,000.00", "108000", True),
        ("until 1 September 2027", "2027-09-01", True),
        ("for 5 days", "3 days", False),
        ("3 times a day for 5 days", "3 days", False),
        ("The glovesbox", "gloves", False),
        ("Co-pay 10%", "co-pay", True),
    ],
)
def test_words_and_numbers_are_found_as_a_reader_would(text: str, wanted: str, there: bool) -> None:
    assert has(text, wanted) is there


def test_the_report_counts_and_shows_what_an_officer_would_see(tmp_path: Path) -> None:
    call = LlmCall("chat", "gemini:x", "global", "chat-v1", "ok", Decimal("0.01"), 4000)
    unproven = Answer(Verdict.NOT_PROVEN, left_out=2, leaves=(WARD,))
    asked = [
        Asked(
            "ASK-1",
            ROOM,
            shown("INR 20,000 of it is payable.", WORKING, Verdict.ANSWERED, CLAUSE),
            "",
            (call,),
        ),
        Asked("ASK-1", NOWHERE, unproven, "", (call, call)),
        Asked("ASK-1", NOWHERE, None, "no model replied", ()),
    ]
    day = date(2026, 12, 24)
    path = write_report(asked, tmp_path, day, "chat-unseen", "chat=gemini:x", Decimal(88))
    text = path.read_text(encoding="utf-8")
    assert path.name == "2026-12-24-chat-unseen-x.md"
    assert "The claims in `evals/labels/chat-unseen.yaml` are made up." in text
    assert '`make eval-chat ARGS="--questions chat-unseen --config chat=gemini:x"`' in text
    assert "| 3 | 1 | 1 | 0 | 1 |" in text
    assert "wrote 3, of which 1 are shown and 2 were left out" in text
    assert "Cost: ₹1.32 a question." in text
    assert "6.0 s for the question in the middle, 8.0 s at most" in text
    assert "- INR 20,000 of it is payable.\n  - working: “Room rent: billed INR 32,000" in text
    assert "- *to open: clause 4.1*" in text
    assert "- *left open, not found: “in which ward”*\n- *2 left out*\n- *not proven*" in text
    assert "Model: gemini:x, prompt chat-v1." in text
