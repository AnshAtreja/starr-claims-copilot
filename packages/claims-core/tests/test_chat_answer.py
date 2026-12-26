"""What a model proposes, and what is left of it on the officer's screen."""

from collections.abc import Callable

import pytest

from claims_core.chat.answer import Answer, Proposal, ProposedStatement, Verdict
from claims_core.chat.answer import prove as prove_for
from claims_core.chat.parts import OpenPart, Why
from claims_core.chat.quotes import Standing
from claims_core.chat.sources import ClaimSources, gather
from claims_core.contract import DocType
from claims_core.ocr import OcrPage

BILL = ["Room rent 108,000.00", "Pharmacy 11,100.00", "Diagnostics 4,800.00"]
CLAUSES = {"4.1": "Room rent limit. Room rent is payable up to 1% of the sum insured per day."}
WORKING = ["Room rent: billed INR 1,08,000, payable INR 60,000.", "Length of stay: 6 days."]


@pytest.fixture
def sources(make_page: Callable[..., OcrPage]) -> ClaimSources:
    return gather([("bill.pdf#1", DocType.BILL, make_page(BILL))], CLAUSES, WORKING)


def says(text: str, *quotes: tuple[str, str]) -> ProposedStatement:
    return ProposedStatement(text, quotes)


QUESTION = "How long was the stay, and should I approve this claim?"


def prove(proposal: Proposal, sources: ClaimSources) -> Answer:
    return prove_for(proposal, sources, QUESTION)


def answered(*statements: ProposedStatement) -> Proposal:
    return Proposal(Verdict.ANSWERED, statements)


def test_a_statement_is_shown_with_what_it_rests_on(sources: ClaimSources) -> None:
    text = "The room was billed at \u20b91,08,000, of which \u20b960,000 is payable (clause 4.1)."
    working = ("W1", "Room rent: billed INR 1,08,000, payable INR 60,000.")
    clause = ("clause 4.1", "Room rent is payable up to 1% of the sum insured per day.")
    answer = prove(answered(says(text, working, clause)), sources)
    assert (answer.verdict, answer.left_out) == (Verdict.ANSWERED, 0)
    [statement] = answer.statements
    assert [quote.source.label for quote in statement.quotes] == ["W1", "4.1"]
    assert {quote.standing for quote in statement.quotes} == {Standing.PROVEN}


def test_the_clause_that_the_working_names_is_there_to_be_read(
    make_page: Callable[..., OcrPage],
) -> None:
    clauses = CLAUSES | {"CR-001.2": "Non-network co-pay.", "5.1": "Gloves are not payable."}
    working = "The rules take INR 50,000 off: the room (clause 4.1), the co-pay (clause CR-001.2)."
    bill = make_page(["Discount as in clause 5.1 of the agreement 500.00"])
    sources = gather([("bill.pdf#1", DocType.BILL, bill)], clauses, [working])
    why = says("The room and the co-pay are cut.", ("W1", working))
    quoted = says("The room is cut.", ("W1", working), ("4.1", "Room rent limit."))
    page = says("There is a discount.", ("P1", "Discount as in clause 5.1 of the agreement"))
    for statements, clauses in (
        ([why, page, why], ["4.1", "CR-001.2"]), ([why, quoted], ["CR-001.2"]), ([page], []),
    ):  # fmt: skip
        answer = prove(answered(*statements), sources)
        assert len(answer.statements) == len(statements)
        assert [clause.label for clause in answer.clauses] == clauses


@pytest.mark.parametrize(
    "statement",
    [
        says("Medicines and tests cost \u20b915,900 together.",  # 11,100 and 4,800, added up
             ("P1", "Pharmacy 11,100.00"), ("P1", "Diagnostics 4,800.00")),
        says("The patient stayed seven days.", ("W2", "Length of stay: 6 days.")),
        says("The nursing was billed.", ("P1", "Nursing charges 4,000.00")),  # not on the page
        says("The plan pays for the room.", ("9.9", "Room rent is payable")),  # no such clause
        says("The room was too expensive."),  # rests on nothing
        says("The stay was 2 days.", ("W2", "Length of stay")),  # W2's own number proves nothing
    ],
)  # fmt: skip
def test_what_is_not_proven_is_left_out(
    sources: ClaimSources, statement: ProposedStatement
) -> None:
    answer = prove(answered(statement), sources)
    assert (answer.verdict, answer.statements) == (Verdict.NOT_PROVEN, ())
    assert answer.left_out == 1


def test_the_officer_is_told_how_much_is_missing_and_where_to_look(sources: ClaimSources) -> None:
    good = says("The pharmacy bill is INR 11,100.", ("P1", "Pharmacy 11,100.00"))
    bad = says("There were implants.", ("P1", "Implants 40,000.00"))
    answer = prove(answered(good, bad, bad), sources)
    assert answer.verdict is Verdict.PARTLY
    assert [statement.text for statement in answer.statements] == [good.text]
    assert (answer.left_out, answer.look_at) == (2, ("bill.pdf#1",))


def test_one_quote_that_fails_takes_its_statement_with_it(sources: ClaimSources) -> None:
    half = says("Pharmacy and implants were billed.",
                ("P1", "Pharmacy 11,100.00"), ("P1", "Implants 40,000.00"))  # fmt: skip
    assert prove(answered(half), sources).statements == ()


@pytest.mark.parametrize(
    ("said", "shown", "expected"),
    [
        (Verdict.NOT_FOUND, False, Verdict.NOT_FOUND),
        (Verdict.NOT_FOUND, True, Verdict.PARTLY),  # it found something after all
        (Verdict.PARTLY, True, Verdict.PARTLY),
        (Verdict.DECLINED, True, Verdict.DECLINED),  # what the draft says, and no advice
        (Verdict.DECLINED, False, Verdict.DECLINED),
        (Verdict.ANSWERED, False, Verdict.NOT_PROVEN),  # an answer without a word of proof
    ],
)
def test_the_verdict_is_the_models_only_as_far_as_the_check_agrees(
    sources: ClaimSources, said: Verdict, shown: bool, expected: Verdict
) -> None:
    good = says("The stay was 6 days.", ("W2", "Length of stay: 6 days."))
    assert prove(Proposal(said, (good,) if shown else ()), sources).verdict is expected


STAY = says("The stay was 6 days.", ("W2", "Length of stay: 6 days."))
APPROVE = OpenPart("should I approve this claim", Why.DECLINED)


@pytest.mark.parametrize(
    ("said", "statements", "leaves", "expected"),
    [
        # A model that calls the answer whole and names a part it left open contradicts itself.
        (Verdict.ANSWERED, (STAY,), (APPROVE,), Verdict.PARTLY),
        (Verdict.ANSWERED, (STAY,), (), Verdict.ANSWERED),
        (Verdict.DECLINED, (STAY,), (APPROVE,), Verdict.DECLINED),
        (Verdict.PARTLY, (), (APPROVE,), Verdict.DECLINED),
        (Verdict.PARTLY, (), (APPROVE, OpenPart("How long", Why.NOT_FOUND)), Verdict.NOT_FOUND),
    ],
)
def test_an_answer_that_leaves_a_part_open_is_not_a_whole_one(
    sources: ClaimSources, said: Verdict, statements: tuple[ProposedStatement, ...],
    leaves: tuple[OpenPart, ...], expected: Verdict,
) -> None:  # fmt: skip
    answer = prove(Proposal(said, statements, leaves=leaves), sources)
    assert (answer.verdict, answer.leaves) == (expected, leaves)


@pytest.mark.parametrize(
    ("named", "shown"),
    [
        ("Should I approve this claim?", ["should I approve this claim"]),  # as it was asked
        ("the claim is a fraud", [""]),  # not the officer's words, so they are not shown
        ("", [""]),
        (QUESTION, []),  # all of it: the verdict says that already
    ],
)
def test_a_part_left_open_is_named_in_the_words_of_the_question(
    sources: ClaimSources, named: str, shown: list[str]
) -> None:
    part = OpenPart(named, Why.DECLINED)
    answer = prove(Proposal(Verdict.DECLINED, (), leaves=(part, part)), sources)
    assert [part.words for part in answer.leaves] == shown
