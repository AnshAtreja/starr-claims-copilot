"""A claim with a bill and a discharge summary in Hindi, from the models' copies to the amount.

The models are scripted, so this shows what code makes of a right copy and of a wrong one. How well
a model reads Hindi is measured by the evals (make eval-hindi).
"""

import asyncio
from dataclasses import replace
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from PIL import Image

from claims_core.contract import Decision, DocType, FraudFlag
from claims_core.hindi.reading import Charge, HindiPage, Written
from claims_core.merge import DOUBTFUL
from claims_core.ocr import OcrPage
from claims_core.readings import Method, PageReading, WrittenLine, reading_from_text
from claims_core.unanswered import NO_ANSWER, NOT_SET_UP
from claims_infra.bills import InMemoryBillRegister
from claims_infra.errors import LlmUnavailableError
from claims_infra.rulesets import load_rulebook
from claims_worker.context import ClaimFile, ClaimRun, Deps
from claims_worker.pipeline import run_pipeline
from claims_worker.stages.hindi import DONE, READ_ONCE, UNSURE

BOOK = load_rulebook(Path(__file__).resolve().parents[3] / "rulesets")
KINDS = {600: DocType.BILL, 640: DocType.DISCHARGE_SUMMARY, 680: DocType.ID_CARD}

STAY = {
    "hospital": "जीवन ज्योति नेत्रालय", "patient_name": "सुनील जोशी", "sex": "पुरुष", "age": "58",
    "admission_date": "12 नवंबर 26", "discharge_date": "13 नवंबर 26",
}  # fmt: skip
LINES = (("ऑपरेशन थिएटर शुल्क", "33,000"), ("सर्जन की फीस", "20,000"),
         ("दवाइयाँ", "4,500"), ("दस्ताने", "500"))  # fmt: skip
CARD = {"member_name": "Suneel Joshi", "policy_number": "SH-1", "plan": "Starr Smart Health",
        "dob": "1968-04-02", "sum_insured": "5,00,000"}  # fmt: skip
FIRST = {
    DocType.BILL: reading_from_text("", DocType.BILL, {**STAY, "printed_total": "58,000"}, LINES),
    DocType.DISCHARGE_SUMMARY: reading_from_text(
        "", DocType.DISCHARGE_SUMMARY, {**STAY, "diagnosis": "मोतियाबिंद"}
    ),
    DocType.ID_CARD: reading_from_text("", DocType.ID_CARD, CARD),
}
ENGLISH = {
    "जीवन ज्योति नेत्रालय": "Jeevan Jyoti Netralaya", "सुनील जोशी": "Sunil Joshi",
    "मोतियाबिंद": "Cataract", "ऑपरेशन थिएटर शुल्क": "Operation theatre charges",
    "सर्जन की फीस": "Surgeon's fee", "दवाइयाँ": "Medicines", "दस्ताने": "Gloves",
}  # fmt: skip


class NoOcr:
    engine = "none"

    def read(self, image: bytes) -> OcrPage:
        with Image.open(BytesIO(image)) as page:
            return OcrPage(*page.size, (), self.engine)


class FirstReader:
    """Copies every page as it stands. It knows a page by its width."""

    async def classify(self, page_id: str, image: bytes) -> DocType:
        with Image.open(BytesIO(image)) as page:
            return KINDS[page.width]

    async def read(
        self, page_id: str, image: bytes, doc_type: DocType, *, reread: bool = False
    ) -> PageReading:
        read = FIRST[doc_type]
        return PageReading(page_id, doc_type, read.fields, read.line_items)


class SecondReader:
    def __init__(self, english: dict[str, str] | None = None, *, down: bool = False) -> None:
        self.english, self.down = english or ENGLISH, down
        self.pages: list[str] = []

    async def read(self, page_id: str, image: bytes, doc_type: DocType) -> HindiPage:
        self.pages.append(page_id)
        if self.down:
            raise LlmUnavailableError("scripted outage", retryable=True)
        first = FIRST[doc_type]
        fields = {n: Written(f.raw, self.english.get(f.raw)) for n, f in first.fields.items()}
        charges = tuple(
            Charge(Written(i.description, self.english.get(i.description)), i.raw_amount)
            for i in first.line_items
        )
        return HindiPage(fields, charges, (WrittenLine("मरीज: सुनील जोशी", "Patient: Sunil Joshi"),))


class MissesTheLastLine(SecondReader):
    async def read(self, page_id: str, image: bytes, doc_type: DocType) -> HindiPage:
        page = await super().read(page_id, image, doc_type)
        return replace(page, charges=page.charges[:-1])


class ReadsOtherwise(SecondReader):
    def __init__(self, **differs: str) -> None:
        super().__init__()
        self.differs = {name: Written(text) for name, text in differs.items()}

    async def read(self, page_id: str, image: bytes, doc_type: DocType) -> HindiPage:
        page = await super().read(page_id, image, doc_type)
        return replace(page, fields={**page.fields, **self.differs})


def blank(width: int) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (width, 400), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def processed(second: SecondReader | None) -> ClaimRun:
    run = ClaimRun("CLM-H1", [ClaimFile(f"{w}.png", blank(w)) for w in KINDS])
    asyncio.run(run_pipeline(run, deps(second)))
    return run


def deps(second: SecondReader | None) -> Deps:
    return Deps(NoOcr(), FirstReader(), BOOK, InMemoryBillRegister(), hindi=second)


def test_a_bill_in_hindi_is_worked_out_like_one_in_english() -> None:
    second = SecondReader()
    run = processed(second)
    assert run.outcome is not None
    # 58,000 less 500 for the gloves (clause 5.1), and at most 40,000 for one eye (clause 4.3)
    assert (run.outcome.decision, run.outcome.payable) == (Decision.PARTIAL, Decimal(40_000))
    assert run.signals == ()
    assert run.facts is not None
    assert run.facts.value("patient_name") == "Suneel Joshi"  # as the ID card spells it
    assert run.facts.value("admission_date") == "2026-11-12"
    assert run.facts.value("diagnosis") == "Cataract"
    assert second.pages == ["600.png#1", "640.png#1"]  # never the ID card, which is in English
    assert [page.read_by for page in run.pages] == [f"model+ocr, {DONE}"] * 2 + ["model+ocr"]
    assert all(page.notes == [] for page in run.pages)


def test_a_wrong_translation_does_not_reach_the_amount() -> None:
    run = processed(SecondReader({**ENGLISH, "दस्ताने": "Medicines", "मोतियाबिंद": "Fever"}))
    assert run.outcome is not None
    assert run.outcome.payable == Decimal(40_000)
    assert run.pages[0].reading is not None
    gloves = run.pages[0].reading.line_items[3]
    assert (gloves.description, gloves.written) == ("Gloves", "दस्ताने")
    assert run.pages[0].notes == [UNSURE]


def test_a_line_that_only_one_model_saw_is_not_left_out_in_silence(monkeypatch) -> None:
    """The bill adds up without the gloves. That is likely right, but an officer should know."""
    bill = reading_from_text("", DocType.BILL, {**STAY, "printed_total": "57,500"}, LINES)
    monkeypatch.setitem(FIRST, DocType.BILL, bill)
    run = processed(MissesTheLastLine())
    assert run.pages[0].reading is not None
    assert len(run.pages[0].reading.line_items) == 3
    assert run.signals == ()
    assert run.pages[0].notes == [UNSURE]


def test_without_a_second_model_code_translates_and_the_officer_is_told() -> None:
    for reader, why in ((SecondReader(down=True), NO_ANSWER), (None, NOT_SET_UP)):
        run = processed(reader)
        assert run.outcome is not None  # one model's word is not enough to draft a payment
        assert (run.outcome.decision, run.outcome.payable) == (Decision.QUERY, Decimal(40_000))
        assert run.pages[0].notes == [f"{READ_ONCE} {why}", UNSURE]
        assert run.pages[1].notes == [f"{READ_ONCE} {why}"]


def test_a_bill_that_adds_up_for_one_model_only_is_a_question() -> None:
    """A bad photo of HI-4: both models misread a line, and one of them the total to match. The bill
    does not add up, and the draft said "approve"."""
    run = processed(ReadsOtherwise(printed_total="68,000"))
    assert run.outcome is not None
    assert run.outcome.decision is Decision.QUERY
    assert run.outcome.reasons[0] == "The printed total could not be read for certain"
    assert run.signals == ()  # a doubt, not an accusation
    assert run.facts is not None
    assert run.facts.fields["total_billed"].confidence == DOUBTFUL
    assert run.pages[0].reading is not None
    assert {line.confidence for line in run.pages[0].reading.line_items} == {DOUBTFUL}


def test_a_mistake_that_both_models_make_accuses_nobody(monkeypatch) -> None:
    """Both read "13 नवंबर" on the bill as "3 नवंबर", a day before the admission. If they agree on
    every number, that is evidence. If they read two ages, the page is hard to read."""
    says = {**STAY, "discharge_date": "3 नवंबर 26", "printed_total": "58,000"}
    monkeypatch.setitem(FIRST, DocType.BILL, reading_from_text("", DocType.BILL, says, LINES))
    clear, hard = processed(SecondReader()), processed(ReadsOtherwise(age="53"))
    assert [signal.code for signal in clear.signals] == [FraudFlag.IMPOSSIBLE_DATES]
    assert hard.signals == ()
    assert hard.outcome is not None
    reason = "Discharge date before admission date on documents (clause 7.4)"
    assert (hard.outcome.decision, hard.outcome.reasons[0]) == (Decision.QUERY, reason)


def test_a_retry_does_not_read_a_page_again() -> None:
    second = SecondReader()
    run = processed(second)
    asyncio.run(run_pipeline(run, deps(second)))
    assert len(second.pages) == 2


def test_another_persons_name_in_hindi_is_still_flagged(monkeypatch) -> None:
    card = reading_from_text("", DocType.ID_CARD, {**CARD, "member_name": "Anil Verma"})
    monkeypatch.setitem(FIRST, DocType.ID_CARD, card)
    run = processed(SecondReader())
    assert [signal.code for signal in run.signals] == [FraudFlag.NAME_AGE_MISMATCH]


def test_a_total_that_two_models_read_the_same_can_be_a_false_one(monkeypatch) -> None:
    bill = reading_from_text("", DocType.BILL, {**STAY, "printed_total": "98,000"}, LINES)
    monkeypatch.setitem(FIRST, DocType.BILL, bill)
    run = processed(SecondReader())
    assert [signal.code for signal in run.signals] == [FraudFlag.TOTAL_MISMATCH]
    assert run.pages[0].reading is not None
    assert run.pages[0].reading.fields["printed_total"].method is Method.MODELS
