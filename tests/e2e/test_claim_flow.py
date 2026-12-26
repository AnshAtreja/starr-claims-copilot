"""A claim's whole path: the eval hook queues it, a worker processes it, the status URL reports it.

Real Postgres, storage, PDF rendering, page classification, OCR reading, field resolution, rulesets
and adjudication; only the OCR engine is a stand-in (it returns fixed words), so the test is fast
and deterministic. Skipped when no Postgres is reachable.
"""

import asyncio
import base64
import io
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import date
from functools import partial
from pathlib import Path
from typing import Any, LiteralString
from urllib.parse import urlsplit
from uuid import UUID

import httpx2
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from claims_api.main import create_app
from claims_api.workbench.demo_users import DEMO_USERS
from claims_core.chat.answer import Exchange, Proposal, ProposedStatement
from claims_core.chat.answer import Verdict as ChatVerdict
from claims_core.chat.parts import OpenPart, Why
from claims_core.chat.sources import ClaimSources
from claims_core.contract import Decision, DocType
from claims_core.member import PolicyRecord
from claims_core.ocr import Box, OcrPage, OcrWord
from claims_core.ports import AnswerListener, PageReader, PolicyDirectory
from claims_core.readings import reading_from_text
from claims_core.reconcile import Verdict
from claims_core.review import Kind
from claims_core.unanswered import NO_ANSWER
from claims_infra.db.audit import claim_events, verify_chain
from claims_infra.db.bills_repo import PostgresBillRegister
from claims_infra.db.claims_repo import PROCESS_CLAIM, NewClaim, NewFile, create_claim, get_claim
from claims_infra.db.decisions_repo import PUSH_DECISION, NewDecision, record_decision
from claims_infra.db.hospitals_repo import PostgresHospitalDirectory
from claims_infra.db.pages_repo import load_pages
from claims_infra.db.pool import Pool
from claims_infra.db.questions_repo import ANSWER_QUESTION
from claims_infra.db.read_again import retry_claim
from claims_infra.errors import CoreUnavailableError, LlmUnavailableError
from claims_infra.queue import Job, JobQueue
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage
from claims_worker.calls import ClaimCallSink
from claims_worker.chat import answer_question, serve_questions
from claims_worker.context import Deps
from claims_worker.jobs import Failure, serve
from claims_worker.process import WorkerContext, mark_failed, process_claim
from claims_worker.push import SyncContext, push_decision
from claims_worker.reconcile import reconcile

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]

BOOK = load_rulebook(Path(__file__).resolve().parents[2] / "rulesets")

BILL = (
    "CITY CARE HOSPITAL",
    "FINAL BILL",
    "Bill No: B-1001",
    "Patient Name: Ravi Kumar",
    "Date of Admission: 10/11/2026",
    "Date of Discharge: 12/11/2026",
    "Particulars Amount",
    "Room Rent General Ward @ 2,000/day x 2 4,000.00",
    "Consultation Charges 1,500.00",
    "Grand Total 5,500.00",
)
SUMMARY = (
    "CITY CARE HOSPITAL",
    "DISCHARGE SUMMARY",
    "Patient Name: Ravi Kumar",
    "Date of Admission: 10/11/2026",
    "Date of Discharge: 12/11/2026",
    "Diagnosis: Acute gastroenteritis (A09)",
)
CARD = (
    "STARR HEALTH INSURANCE",
    "MEMBER ID CARD",
    "Member Name: Ravi Kumar",
    "Policy No: SH-12345",
    "Plan: Starr Smart Health",
    "DOB: 01/05/1980",
    "Sum Insured: 5,00,000",
)
LETTER = ("CITY CARE HOSPITAL", "Please rest for three days")  # no word that the rules know
PAPERS = (BILL, SUMMARY, CARD, LETTER)
IN_2027 = tuple(tuple(row.replace("2026", "2027") for row in paper) for paper in PAPERS)
# In and out on one day, in a bed that costs more than the Rs 5,000 a day of clause 4.1
SAME_DAY = tuple(
    tuple(row.replace("12/11/", "10/11/").replace("@ 2,000/day x 2 4,000", "@ 6,000/day x 1 6,000")
          .replace("Total 5,500", "Total 7,500") for row in paper)
    for paper in IN_2027
)  # fmt: skip
EXPECTED_FIELDS = {
    "patient_name": "Ravi Kumar",
    "admission_date": "2026-11-10",
    "discharge_date": "2026-11-12",
    "diagnosis": "Acute gastroenteritis",
    "total_billed": 5500,
}


def pdf(width_pt: int) -> bytes:
    """A blank one-page PDF; its width tells the stand-in OCR which page it is."""
    buffer = io.BytesIO()
    Image.new("RGB", (width_pt, 480), "white").save(buffer, format="PDF", resolution=72)
    return buffer.getvalue()


BILL_PDF, SUMMARY_PDF, CARD_PDF = pdf(360), pdf(432), pdf(504)  # ~1000, 1200, 1400 px wide
LETTER_PDF = pdf(576)  # ~1600 px


class StandInOcr:
    """Returns the words of one of the documents, laid out in rows, by the page's width."""

    engine = "stand-in"

    def __init__(self, papers: tuple[tuple[str, ...], ...] = PAPERS) -> None:
        self.papers, self.calls = papers, 0

    def read(self, image: bytes) -> OcrPage:
        self.calls += 1
        with Image.open(io.BytesIO(image)) as page:
            width, height = page.size
        limits = (1100, 1300, 1500, 1700)
        rows = next(t for t, limit in zip(self.papers, limits, strict=True) if width < limit)
        words: list[OcrWord] = []
        for line, text in enumerate(rows):
            x, y = 60, 80 + line * 60
            for word in text.split():
                words.append(OcrWord(word, 0.95, Box(x, y, x + 18 * len(word), y + 36), line))
                x += 18 * len(word) + 20
        return OcrPage(width, height, tuple(words), self.engine)


class ReaderOutOfReach:
    """The AI service. While it is `down`, no model answers; else it copies the page as printed."""

    down = True

    def __init__(self) -> None:
        self.asked: list[str] = []

    async def classify(self, page_id: str, image: bytes) -> Any:
        self._answers(page_id)
        return DocType.OTHER

    async def read(self, page_id: str, image: bytes, doc_type: Any, *, reread: bool = False) -> Any:
        self._answers(page_id)
        lines = (("Room Rent General Ward", "4,000.00"), ("Consultation Charges", "1,500.00"))
        bill = doc_type is DocType.BILL
        printed = {"printed_total": "5,500.00"} if bill else {"patient_name": "Ravi Kumar"}
        return reading_from_text(page_id, doc_type, printed, lines if bill else ())

    def _answers(self, page_id: str) -> None:
        self.asked.append(page_id)
        if self.down:
            raise LlmUnavailableError("no model answers", retryable=True)


class BrokenReader:
    async def classify(self, page_id: str, image: bytes) -> Any:
        raise LlmUnavailableError("no model answers", retryable=True)

    async def read(self, page_id: str, image: bytes, doc_type: Any, *, reread: bool = False) -> Any:
        raise RuntimeError("worker crashed while reading")


def settings_for(database_url: str, storage: Path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "_env_file": None,  # not what the developer has set for the local stack
        "extract_with_model": True,
        "database_url": database_url,
        "storage_local_root": str(storage),
        "public_base_url": "https://claims.example",
        "eval_hook_enabled": True,
    }
    return Settings(**(values | overrides))


async def work_one_job(settings: Settings, pool: Pool, ocr: StandInOcr,
                       reader: PageReader | None = None,
                       policies: PolicyDirectory | None = None) -> None:  # fmt: skip
    queue = JobQueue(pool, [PROCESS_CLAIM], owner="test")
    job = await queue.lease()
    assert job is not None
    async with httpx2.AsyncClient(trust_env=False) as client:
        storage = LocalStorage(Path(settings.storage_local_root))
        deps = Deps(ocr, reader, BOOK, PostgresBillRegister(pool), policies=policies,
                    hospitals=PostgresHospitalDirectory(pool), concurrency=1)  # fmt: skip
        ctx = WorkerContext(pool, storage, client, deps, ClaimCallSink(), settings)
        await process_claim(job, ctx)
    await queue.complete(job)


async def queue_claim(
    pool: Pool, storage: LocalStorage, external_id: str, pdfs: dict[str, bytes], *, key: str
) -> UUID:
    """A claim whose files are already in storage, with its job queued."""
    files = [
        NewFile(name, sha256="x", media_type="application/pdf", size_bytes=len(data),
                storage_key=await storage.put(data, prefix="files"))
        for name, data in pdfs.items()
    ]  # fmt: skip
    async with pool.connection() as conn:
        claim_id, _ = await create_claim(
            conn, NewClaim(external_id, "SH-12345", "seed", None, key, files)
        )
    return claim_id


def to_the_hook(*, network: bool) -> dict[str, Any]:
    return {
        "claim_id": "CLM-T1",
        "policy_number": "SH-12345",
        "files": [
            base64.b64encode(BILL_PDF).decode(),
            {"name": "discharge.pdf", "content": base64.b64encode(SUMMARY_PDF).decode()},
            {"name": "card.pdf", "content": base64.b64encode(CARD_PDF).decode()},
        ],
        "network": network,
    }


def test_the_eval_hook_returns_ready_with_the_contract_shape(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    settings, body = settings_for(database_url, tmp_path), to_the_hook(network=True)
    with TestClient(create_app(settings)) as client:
        accepted = client.post("/api/eval/claims", json=body)
        assert accepted.status_code == 200
        assert set(accepted.json()) == {"status_url"}
        status_url = accepted.json()["status_url"]
        assert status_url.startswith("https://claims.example/api/eval/claims/")
        assert client.post("/api/eval/claims", json=body).json()["status_url"] == status_url
        path = urlsplit(status_url).path
        assert client.get(path).json() == {"status": "queued", "result": None}

        async def work() -> None:
            async with db() as pool:
                await work_one_job(settings, pool, StandInOcr())

        asyncio.run(work())
        status = client.get(path)

    assert status.status_code == 200
    payload = status.json()
    assert set(payload) == {"status", "result"}
    assert payload["status"] == "ready"
    # The brief's four, and the one that CR-001 added
    assert set(payload["result"]) == {
        "decision", "payable_amount", "fields", "fraud_flags", "claim_type",
    }  # fmt: skip
    assert payload["result"]["claim_type"] == "inpatient"
    assert payload["result"]["fields"] == EXPECTED_FIELDS
    # Smart plan, 1% of Rs 5,00,000 = Rs 5,000 a day; the Rs 2,000 room is within it
    assert payload["result"]["decision"] == "approve"
    assert payload["result"]["payable_amount"] == 5500
    assert payload["result"]["fraud_flags"] == []

    async def stored() -> None:
        async with db() as pool, pool.connection() as conn:
            row = await (await conn.execute(
                "select id, ruleset_version, decision, payable from adjudications"
            )).fetchone()  # fmt: skip
            assert row is not None
            assert (row["ruleset_version"], row["decision"]) == ("smart-2026.1", "approve")
            lines = await (await conn.execute(
                "select category, category_source, citation, steps from adjudication_lines"
                " where adjudication_id = %s order by position", (row["id"],),
            )).fetchall()  # fmt: skip
            assert [line["category"] for line in lines] == ["room_rent", "doctor_visits"]
            assert all(line["citation"]["clause_id"] for line in lines)
            cursor = await conn.execute(
                "select payload from audit_events where event_type = 'draft_decision'"
            )
            (event,) = await cursor.fetchall()
            assert event["payload"]["adjudication_id"] == str(row["id"])
            assert event["payload"]["ruleset_version"] == "smart-2026.1"

    asyncio.run(stored())


@pytest.mark.parametrize(
    ("papers", "network", "expected"),
    [
        (IN_2027, True, ("approve", 5500, "inpatient")),
        (IN_2027, False, ("partial", 4675, "inpatient")),  # less 15%
        (SAME_DAY, True, ("approve", 7500, "daycare")),  # no room limit
        (SAME_DAY, False, ("partial", 6375, "daycare")),
        (PAPERS, False, ("approve", 5500, "inpatient")),  # admitted in 2026: as before
    ],
)
def test_the_hook_follows_the_rules_of_the_admission_date(
    database_url: str, db: PoolFactory, tmp_path: Path, papers: Any, network: bool,
    expected: tuple[str, int, str],
) -> None:  # fmt: skip
    settings = settings_for(database_url, tmp_path)

    async def work() -> None:
        async with db() as pool:
            await work_one_job(settings, pool, StandInOcr(papers))

    with TestClient(create_app(settings)) as client:
        accepted = client.post("/api/eval/claims", json=to_the_hook(network=network)).json()
        asyncio.run(work())
        result = client.get(urlsplit(accepted["status_url"]).path).json()["result"]
    assert (result["decision"], result["payable_amount"], result["claim_type"]) == expected


def test_a_result_from_before_there_were_claim_types_can_still_be_read(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    settings = settings_for(database_url, tmp_path)

    async def finished_by_the_version_before() -> None:
        async with db() as pool:
            await work_one_job(settings, pool, StandInOcr())
            async with pool.connection() as conn:
                await conn.execute("update claims set result = result - 'claim_type'")

    with TestClient(create_app(settings)) as client:
        accepted = client.post("/api/eval/claims", json=to_the_hook(network=True)).json()
        asyncio.run(finished_by_the_version_before())
        result = client.get(urlsplit(accepted["status_url"]).path).json()["result"]
    assert (result["claim_type"], result["payable_amount"]) == ("inpatient", 5500)


def test_the_same_request_is_a_new_claim_later_and_another_try_after_a_failure(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    body = {"claim_id": "CLM-T1", "policy_number": "SH-12345", "network": True,
            "files": [base64.b64encode(BILL_PDF).decode()]}  # fmt: skip

    def change(statement: LiteralString) -> None:
        async def go() -> None:
            async with db() as pool, pool.connection() as conn:
                await conn.execute(statement)

        asyncio.run(go())

    with TestClient(create_app(settings_for(database_url, tmp_path))) as client:

        def send() -> str:
            return str(client.post("/api/eval/claims", json=body).json()["status_url"])

        first = send()
        change("update claims set status = 'failed'")
        change("update jobs set status = 'dead', attempts = 5")
        assert send() == first
        assert client.get(urlsplit(first).path).json()["status"] == "queued"

        change("update claims set created_at = now() - interval '6 minutes'")
        second = send()
        assert second != first
        assert send() == second
        assert client.get(urlsplit(first).path).status_code == 200  # the old address still works


def test_the_hook_is_hidden_unless_enabled(database_url: str, tmp_path: Path) -> None:
    settings = settings_for(database_url, tmp_path, eval_hook_enabled=False)
    with TestClient(create_app(settings)) as client:
        body = {"claim_id": "C", "policy_number": "P", "files": ["https://f.test/a.pdf"]}
        assert client.post("/api/eval/claims", json=body).status_code == 404
        assert (
            client.get("/api/eval/claims/00000000-0000-0000-0000-000000000000").status_code == 404
        )


@pytest.mark.parametrize(
    "body",
    [
        {"claim_id": "C", "policy_number": "P", "files": []},
        {"claim_id": "C", "policy_number": "P", "files": ["ftp://f.test/a.pdf"]},
        {"claim_id": "C", "policy_number": "P", "files": ["https://f.test/a.pdf"] * 21},
        {"policy_number": "P", "files": ["https://f.test/a.pdf"]},
    ],
)
def test_bad_requests_are_refused_with_422(
    database_url: str, tmp_path: Path, body: dict[str, Any]
) -> None:
    with TestClient(create_app(settings_for(database_url, tmp_path))) as client:
        assert client.post("/api/eval/claims", json=body).status_code == 422


def test_an_unknown_claim_is_404(database_url: str, tmp_path: Path) -> None:
    with TestClient(create_app(settings_for(database_url, tmp_path))) as client:
        assert (
            client.get("/api/eval/claims/00000000-0000-0000-0000-000000000000").status_code == 404
        )


def test_a_retried_claim_resumes_from_its_last_checkpoint(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    settings = settings_for(database_url, tmp_path)
    storage = LocalStorage(tmp_path)

    async def scenario() -> None:
        async with db() as pool:
            pdfs = {"bill.pdf": BILL_PDF, "summary.pdf": SUMMARY_PDF, "letter.pdf": LETTER_PDF}
            claim_id = await queue_claim(pool, storage, "CLM-T2", pdfs, key="resume-test")
            first_ocr = StandInOcr()
            with pytest.raises(RuntimeError, match="crashed"):  # dies in the extract stage
                await work_one_job(settings, pool, first_ocr, BrokenReader())
            assert first_ocr.calls == 3
            async with pool.connection() as conn:  # the crashed job's lease runs out
                await conn.execute("update jobs set lease_expires_at = now() - interval '1 s'")
                claim = await get_claim(conn, claim_id)
                assert claim is not None
                assert (claim.status, claim.stage) == ("processing", "classify")

            second_ocr = StandInOcr()
            await work_one_job(settings, pool, second_ocr)
            assert second_ocr.calls == 0  # pages, OCR and page types came back from Postgres
            async with pool.connection() as conn:
                claim = await get_claim(conn, claim_id)
                assert claim is not None
                assert claim.status == "ready"
                assert claim.result is not None
                assert claim.result["fields"] == EXPECTED_FIELDS
                pages = await load_pages(conn, claim_id)
            bill = next(p for p in pages if p.doc_type is not None and p.doc_type.value == "bill")
            assert bill.reading is not None
            assert [str(item.amount) for item in bill.reading.line_items] == ["4000.00", "1500.00"]
            assert bill.reading.fields["patient_name"].box is not None
            assert isinstance(UUID(str(bill.id)), UUID)
            letter = next(p for p in pages if p.page_key == "letter.pdf#1")
            assert letter.classified_by == "guess"
            assert "not recognised" in letter.notes[0]  # told before the crash, and kept

    asyncio.run(scenario())


def test_a_claim_that_takes_its_worker_down_every_time_is_given_up_until_a_person_asks(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    settings = settings_for(database_url, tmp_path)

    async def scenario() -> None:
        async with db() as pool:
            storage = LocalStorage(tmp_path)
            claim_id = await queue_claim(pool, storage, "CLM-T3", {"bill.pdf": BILL_PDF}, key="k")
            queue = JobQueue(pool, [PROCESS_CLAIM], owner="test")
            for _ in range(5):  # the worker takes the claim and is never heard of again
                assert await queue.lease() is not None
                async with pool.connection() as conn:
                    await conn.execute("update jobs set lease_expires_at = now() - interval '1 s'")

            stop = asyncio.Event()

            async def run(job: Job) -> None:
                raise AssertionError("it would only take this worker down as well")

            async def give_up(job: Job, failure: Failure) -> None:
                await mark_failed(job, failure, WorkerContext(pool, *[None] * 5))  # type: ignore[arg-type]
                stop.set()

            work = serve(queue, run, give_up, at_once=1, poll_s=0.01, stop=stop)
            await asyncio.wait_for(work, timeout=5)
            async with pool.connection() as conn:
                claim = await get_claim(conn, claim_id)
                assert claim is not None
                assert claim.status == "failed"
                assert claim.error == "WorkerLostError: the worker stopped in the last of 5 tries"
                assert (await claim_events(conn, claim_id))[0].event_type == "processing_failed"
                await retry_claim(conn, claim_id, actor="user:asha")  # the cause has been mended
            await work_one_job(settings, pool, StandInOcr())
            async with pool.connection() as conn:
                claim = await get_claim(conn, claim_id)
            assert claim is not None
            assert claim.status == "ready"

    asyncio.run(scenario())


def test_the_same_bill_under_a_second_claim_id_is_flagged_with_its_evidence(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    settings, storage = settings_for(database_url, tmp_path), LocalStorage(tmp_path)
    pdfs = {"bill.pdf": BILL_PDF, "summary.pdf": SUMMARY_PDF, "card.pdf": CARD_PDF}

    async def scenario() -> None:
        async with db() as pool:
            ids = []
            for turn, external_id in enumerate(("CLM-A", "CLM-B", "CLM-A")):
                ids.append(await queue_claim(pool, storage, external_id, pdfs, key=str(turn)))
                await work_one_job(settings, pool, StandInOcr())
            async with pool.connection() as conn:
                results = []
                for claim_id in ids:
                    claim = await get_claim(conn, claim_id)
                    assert claim is not None
                    assert claim.result is not None
                    results.append((claim.result["decision"], claim.result["fraud_flags"]))
                    assert claim.result["payable_amount"] == 5500  # a flag changes no amount
                assert results == [("approve", []), ("query", ["duplicate_bill"]), ("approve", [])]

                cursor = await conn.execute(
                    "select s.*, p.page_key from fraud_signals s join pages p"
                    " on p.id::text = s.evidence -> 0 ->> 'page_id'"
                )
                (signal,) = await cursor.fetchall()
                assert (signal["claim_id"], signal["page_key"]) == (ids[1], "bill.pdf#1")
                assert signal["reason"] == "Bill already presented with claim CLM-A"
                assert signal["evidence"][0]["value"] == "B-1001"  # the bill number on that page
                cursor = await conn.execute(
                    "select event_type from audit_events where claim_id = %s order by id", (ids[1],)
                )
                events = [row["event_type"] for row in await cursor.fetchall()]
                assert events == ["claim_received", "fraud_signals", "draft_decision"]

    asyncio.run(scenario())


def test_a_claim_is_looked_up_in_the_core_decided_by_an_officer_and_delivered_once(
    database_url: str, db: PoolFactory, tmp_path: Path, mock_core: Any
) -> None:
    settings, storage = settings_for(database_url, tmp_path), LocalStorage(tmp_path)
    pdfs = {"bill.pdf": BILL_PDF, "summary.pdf": SUMMARY_PDF, "card.pdf": CARD_PDF}
    core = mock_core.system
    core.policies["SH-12345"] = {
        "PolicyNumber": "SH-12345", "Plan": "SMART", "MemberName": "RAVI KUMAR",
        "Age": "46", "Gender": "M", "DateOfBirth": "1980-05-01", "SumInsured": "100000",
        "FirstPolicyStartDate": "2021-04-01",
    }  # fmt: skip

    async def scenario() -> None:
        async with db() as pool:
            claim_id = await queue_claim(pool, storage, "CLM-T3", pdfs, key="core")
            await work_one_job(settings, pool, StandInOcr(), policies=mock_core.client)
            async with pool.connection() as conn:
                cursor = await conn.execute(
                    "select id, decision, payable, member from adjudications"
                )
                draft = await cursor.fetchone()
                assert draft is not None
                # The core says Rs 1,00,000 where the card says 5,00,000: a room at 1% is Rs 1,000
                # a day, so half of the room rent and of the doctor's fee is payable.
                assert (draft["decision"], draft["payable"]) == ("partial", 2750)
                assert draft["member"]["first_policy_start"] == "2021-04-01"
                assert "sum insured" in draft["member"]["notes"][0]
                decision_id = await record_decision(conn, NewDecision(
                    claim_id, "user:asha", Decision.PARTIAL, draft["payable"], "As drafted",
                    Kind.ACCEPTED,
                ))  # fmt: skip

            core.sessions.clear()  # the core restarts, and then an answer is lost on the way back
            mock_core.wire.lose_answers = 2
            queue = JobQueue(pool, [PUSH_DECISION], owner="test")
            job = await queue.lease()
            assert job is not None
            await push_decision(job, SyncContext(pool, mock_core.client))
            await queue.complete(job)

            (made,) = core.submissions["CLM-T3"]
            assert (made.decision, made.amount) == ("PARTIAL", 2750)
            ((sent, comparison),) = await reconcile(pool, mock_core.client, days=1)
            assert (sent.id, comparison.verdict) == (decision_id, Verdict.SAME)
            async with pool.connection() as conn:
                claim = await get_claim(conn, claim_id)
                assert claim is not None
                assert claim.status == "synced"
                cursor = await conn.execute("select event_type from audit_events order by id")
                events = [row["event_type"] for row in await cursor.fetchall()]
                assert events[-3:] == ["draft_decision", "decided", "core_confirmed"]
                assert await verify_chain(conn) is None

    asyncio.run(scenario())


def test_an_officer_uploads_reviews_and_decides_a_claim_in_the_workbench(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    """What the browser does, over HTTP: every value leads to its place on a page, and every action
    is in the audit trail under the officer's name."""
    settings = settings_for(database_url, tmp_path, seed_demo_users=True)
    username, name, _, password = DEMO_USERS[0]
    files = {"bill.pdf": BILL_PDF, "summary.pdf": SUMMARY_PDF, "card.pdf": CARD_PDF}

    async def work() -> None:
        async with db() as pool:
            await work_one_job(settings, pool, StandInOcr())

    with TestClient(create_app(settings), base_url="https://claims.example") as client:
        client.post("/api/session", json={"username": username, "password": password})
        uploaded = client.post(
            "/api/claims",
            data={"claim_id": "CLM-T5", "policy_number": "SH-12345", "network": "true"},
            files=[("files", file) for file in files.items()],
        )
        claim_url = f"/api/claims/{uploaded.json()['id']}"
        assert client.get(claim_url).json()["draft"] is None  # nobody has read it yet
        asyncio.run(work())

        (waiting,) = client.get("/api/claims").json()["items"]
        assert (waiting["patient"], waiting["draft_payable"]) == ("Ravi Kumar", "5500.00")
        assert client.post(f"{claim_url}/open").status_code == 204
        claim = client.get(claim_url).json()
        assert (claim["status"], claim["reviewer"]) == ("in_review", name)
        pages = {page["id"]: page for page in claim["pages"]}
        values = [field for field in claim["fields"] if field["value"] is not None]
        assert len(values) >= len(EXPECTED_FIELDS)
        lines = claim["adjudication"]["lines"]
        assert [line["payable"] for line in lines] == ["4000.00", "1500.00"]
        for item in (*values, *lines):
            page, box = pages[item["source"]["page_id"]], item["source"]["box"]
            assert 0 <= box["x0"] < box["x1"] <= page["width"], item
            assert 0 <= box["y0"] < box["y1"] <= page["height"], item
        for line in lines:  # the clause a line was placed under can be read in full
            clause = claim["adjudication"]["clauses"][line["citation"]["clause_id"]]
            assert line["citation"]["quote"] in clause

        bill = claim["pages"][0]
        image = client.get(f"{claim_url}/pages/{bill['id']}/image")
        assert image.headers["content-type"] == "image/jpeg"
        with Image.open(io.BytesIO(image.content)) as shown:
            assert shown.size == (bill["width"], bill["height"])  # so the boxes fit it

        decided = client.post(f"{claim_url}/decisions", json={"action": "pay", "amount": "5500"})
        assert decided.status_code == 201
        assert client.get("/api/claims").json()["counts"] == {
            "open": 0, "processing": 0, "decided": 1, "deleted": 0,
        }  # fmt: skip
        history = client.get(f"{claim_url}/audit").json()["entries"]
        assert all(event["intact"] for event in history)
        assert [(event["event_type"], event["actor"]) for event in history] == [
            ("decided", name),
            ("review_started", name),
            ("draft_decision", "system:worker"),
            ("claim_received", name),
        ]


def test_a_claim_read_while_no_model_answered_can_be_read_again(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    """The outage holds up nothing: there is a draft, which says what no model has looked at. Once
    the service is back, the officer has those pages read, and only those."""
    settings = settings_for(database_url, tmp_path, seed_demo_users=True)
    username, _, _, password = DEMO_USERS[0]
    pdfs = {"bill.pdf": BILL_PDF, "card.pdf": CARD_PDF, "letter.pdf": LETTER_PDF}
    reader, ocr = ReaderOutOfReach(), StandInOcr()

    async def arrive() -> UUID:
        async with db() as pool:
            return await queue_claim(pool, LocalStorage(tmp_path), "CLM-T7", pdfs, key="outage")

    async def work() -> None:
        async with db() as pool:
            await work_one_job(settings, pool, ocr, reader)

    with TestClient(create_app(settings), base_url="https://claims.example") as client:
        client.post("/api/session", json={"username": username, "password": password})
        claim_url = f"/api/claims/{asyncio.run(arrive())}"
        asyncio.run(work())
        claim = client.get(claim_url).json()
        assert (claim["status"], claim["unanswered"]) == ("ready", True)
        assert claim["draft"]["payable"] == "5500.00"
        assert all(NO_ANSWER in page["notes"][0] for page in claim["pages"])

        reader.down, reader.asked = False, []
        assert client.post(f"{claim_url}/retry").status_code == 204
        assert client.get(claim_url).json()["draft"] is None
        asyncio.run(work())
        claim = client.get(claim_url).json()
        assert (claim["status"], claim["unanswered"]) == ("ready", False)
        assert [page["read_by"] for page in claim["pages"]] == ["model+ocr", "model+ocr", "ocr"]
        assert all(page["notes"] == [] for page in claim["pages"])
        assert sorted(reader.asked) == ["bill.pdf#1", "card.pdf#1", "letter.pdf#1"]
        assert ocr.calls == 3  # text recognition did not have to look again
        assert client.post(f"{claim_url}/retry").status_code == 409  # there is nothing left to gain


def test_a_claim_read_while_the_core_was_away_can_have_its_policy_looked_up(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    """Only the core knows when a policy began. Without it the draft pays, and says what it
    could not check. With it the claim turns out to lie in the first 30 days,
    which only pay for an accident: a question for the officer."""

    class Core:
        away = True

        async def policy(self, policy_number: str) -> PolicyRecord | None:
            if self.away:
                raise CoreUnavailableError("no answer")
            began = date(2026, 11, 1)  # nine days before the admission
            return PolicyRecord(policy_number, "SMART", "Ravi Kumar", None, None, None, None, began)

    settings = settings_for(database_url, tmp_path, seed_demo_users=True)
    username, _, _, password = DEMO_USERS[0]
    pdfs = {"bill.pdf": BILL_PDF, "card.pdf": CARD_PDF}
    core, ocr = Core(), StandInOcr()

    async def arrive() -> UUID:
        async with db() as pool:
            return await queue_claim(pool, LocalStorage(tmp_path), "CLM-T8", pdfs, key="core")

    async def work() -> None:
        async with db() as pool:
            await work_one_job(settings, pool, ocr, policies=core)

    with TestClient(create_app(settings), base_url="https://claims.example") as client:
        client.post("/api/session", json={"username": username, "password": password})
        claim_url = f"/api/claims/{asyncio.run(arrive())}"
        asyncio.run(work())
        claim = client.get(claim_url).json()
        assert (claim["status"], claim["unanswered"]) == ("ready", True)
        assert not [r for r in claim["draft"]["reasons"] if "within 30 days" in r]
        assert "did not answer" in claim["adjudication"]["member"]["notes"][0]

        core.away = False
        assert client.post(f"{claim_url}/retry").status_code == 204
        asyncio.run(work())
        claim = client.get(claim_url).json()
        assert (claim["status"], claim["unanswered"]) == ("ready", False)
        assert [r for r in claim["draft"]["reasons"] if "admitted within 30 days" in r]
        assert ocr.calls == 2  # no page was read a second time
        assert client.post(f"{claim_url}/retry").status_code == 409


def test_an_officer_is_told_which_file_could_not_be_read(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    settings = settings_for(database_url, tmp_path, seed_demo_users=True)
    username, _, _, password = DEMO_USERS[0]
    pdfs = {"bill.pdf": BILL_PDF, "card.pdf": b"%PDF-1.7 and then nothing"}

    async def scenario() -> UUID:
        async with db() as pool, httpx2.AsyncClient(trust_env=False) as client:
            storage, stop = LocalStorage(tmp_path), asyncio.Event()
            claim_id = await queue_claim(pool, storage, "CLM-T8", pdfs, key="damaged")
            deps = Deps(StandInOcr(), None, BOOK, PostgresBillRegister(pool), concurrency=1)
            ctx = WorkerContext(pool, storage, client, deps, ClaimCallSink(), settings)

            async def give_up(job: Job, failure: Failure) -> None:
                await mark_failed(job, failure, ctx)
                stop.set()

            queue = JobQueue(pool, [PROCESS_CLAIM], owner="test")
            work = serve(
                queue, partial(process_claim, ctx=ctx), give_up, at_once=1, poll_s=0.01, stop=stop
            )
            await asyncio.wait_for(work, timeout=5)
            return claim_id

    with TestClient(create_app(settings), base_url="https://claims.example") as client:
        client.post("/api/session", json={"username": username, "password": password})
        claim_url = f"/api/claims/{asyncio.run(scenario())}"
        claim = client.get(claim_url).json()
        assert claim["status"] == "failed"  # after one try: the same file fails the same way
        assert claim["bad_file"] == {"name": "card.pdf", "problem": "damaged"}


def test_an_officer_is_asked_about_a_hospital_once(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    """Nobody said whether the hospital is in the network. The officer does: the draft is worked out
    again without reading a page twice, and the next claim from there needs no question."""
    settings = settings_for(database_url, tmp_path, seed_demo_users=True)
    username, name, _, password = DEMO_USERS[0]
    pdfs = {"bill.pdf": BILL_PDF, "summary.pdf": SUMMARY_PDF, "card.pdf": CARD_PDF}

    async def arrive(key: str) -> UUID:  # the same claim id, or its bill would be a duplicate
        async with db() as pool:
            return await queue_claim(pool, LocalStorage(tmp_path), "CLM-T6", pdfs, key=key)

    async def work() -> int:
        async with db() as pool:
            ocr = StandInOcr(IN_2027)
            await work_one_job(settings, pool, ocr)
            return ocr.calls

    with TestClient(create_app(settings), base_url="https://claims.example") as client:
        client.post("/api/session", json={"username": username, "password": password})

        def shown(claim_id: UUID) -> dict[str, Any]:
            return dict(client.get(f"/api/claims/{claim_id}").json())

        def decide(seen: dict[str, Any], **body: str) -> int:
            body["adjudication_id"] = seen["adjudication"]["id"]
            return client.post(f"/api/claims/{seen['id']}/decisions", json=body).status_code

        first = asyncio.run(arrive("first"))
        assert asyncio.run(work()) == 3
        unanswered = shown(first)
        draft = unanswered["draft"]
        assert (draft["decision"], draft["payable"]) == ("query", "5500.00")
        assert "not known if the hospital is in the network" in draft["reasons"][0]

        answered = client.put(f"/api/claims/{first}/network", json={"network": False})
        assert answered.status_code == 204
        assert asyncio.run(work()) == 0  # no page is read again
        claim = shown(first)
        assert (claim["network"], claim["network_from"]) == (False, "officer")
        assert (claim["draft"]["decision"], claim["draft"]["payable"]) == ("partial", "4675.00")
        # A colleague who still has the first draft on the screen has to look at the new one.
        assert decide(unanswered, action="query") == 409
        history = client.get(f"/api/claims/{first}/audit").json()["entries"]
        assert [(event["event_type"], event["actor"]) for event in history] == [
            ("draft_decision", "system:worker"),
            ("network_set", name),
            ("draft_decision", "system:worker"),
            ("claim_received", "system:seed"),
        ]

        second = asyncio.run(arrive("second"))
        asyncio.run(work())
        claim = shown(second)
        assert (claim["network"], claim["network_from"]) == (False, "hospital")
        assert (claim["draft"]["decision"], claim["draft"]["payable"]) == ("partial", "4675.00")
        assert decide(claim, action="pay", amount="4675") == 201


class ScriptedChat:
    """Answers like a model that is right about the room, invents an implant and adds up. After each
    sentence it looks at what the officer has on the screen."""

    def __init__(self) -> None:
        self.earlier: Sequence[Exchange] = ()
        self.seen: list[bytes] = []
        self.look: Callable[[], dict[str, Any]] = dict
        self.on_screen: list[dict[str, Any]] = []

    async def answer(
        self, question: str, sources: ClaimSources, picture: Callable[[str], Awaitable[bytes]],
        earlier: Sequence[Exchange] = (), listener: AnswerListener | None = None,
    ) -> Proposal:  # fmt: skip
        self.earlier = earlier
        self.seen = [await picture(page.page_id) for page in sources.pages]
        bill = next(page.label for page in sources.pages if page.doc_type.value == "bill")
        payable = next(w for w in sources.working if w.text.startswith("Room Rent"))
        room = "Room Rent General Ward @ 2,000/day x 2 4,000.00"
        statements = (
            ProposedStatement(
                "The room cost 2,000 a day and is payable in full: INR 4,000.",
                ((bill, room), (payable.label, payable.text)),
            ),
            ProposedStatement("An implant cost 9,000.", ((bill, "Implant 9,000.00"),)),
            ProposedStatement("That makes 5,000 in all.", ((bill, room),)),
        )
        assert listener is not None
        for model in range(2):  # the first model fails after its first sentence
            await listener.begins()
            self.on_screen.append(self.look())
            for statement in statements[: 3 if model else 1]:
                await listener.proposes(statement)
                self.on_screen.append(self.look())
        return Proposal(
            ChatVerdict.ANSWERED, statements, "scripted", "chat-test",
            (OpenPart("the room", Why.NOT_FOUND),),
        )  # fmt: skip


def test_an_officer_asks_about_a_claim_and_sees_only_what_it_says(
    database_url: str, db: PoolFactory, tmp_path: Path
) -> None:
    settings = settings_for(database_url, tmp_path, seed_demo_users=True)
    username, _, _, password = DEMO_USERS[0]
    chat = ScriptedChat()

    @asynccontextmanager
    async def worker() -> AsyncIterator[WorkerContext]:
        async with db() as pool, httpx2.AsyncClient(trust_env=False) as client:
            deps = Deps(StandInOcr(), None, BOOK, PostgresBillRegister(pool))
            storage = LocalStorage(tmp_path)
            yield WorkerContext(pool, storage, client, deps, ClaimCallSink(), settings)

    async def work() -> None:
        async with worker() as ctx:
            queue = JobQueue(ctx.pool, [ANSWER_QUESTION], owner="test")
            job = await queue.lease()
            assert job is not None
            await answer_question(job, ctx, chat)
            await answer_question(job, ctx, chat)  # delivered twice: answered once
            await queue.complete(job)

    async def work_without_a_model() -> None:
        async with worker() as ctx, ctx.pool.connection() as conn:
            await conn.set_autocommit(True)
            stop = asyncio.Event()
            lane = asyncio.create_task(serve_questions(ctx, None, stop))
            waiting = "select 1 from questions where answered_at is null"
            async with asyncio.timeout(10):
                while await (await conn.execute(waiting)).fetchone():
                    await asyncio.sleep(0.02)
            stop.set()
            await lane

    async def read() -> None:
        async with db() as pool:
            await work_one_job(settings, pool, StandInOcr())

    with TestClient(create_app(settings), base_url="https://claims.example") as client:
        sent = client.post("/api/eval/claims", json=to_the_hook(network=True)).json()
        asyncio.run(read())
        client.post("/api/session", json={"username": username, "password": password})
        claim = f"/api/claims/{sent['status_url'].rsplit('/', 1)[-1]}"
        path = f"{claim}/questions"
        assert client.post(path, json={"question": "What about the room?"}).status_code == 201
        chat.look = lambda: client.get(path).json()["questions"][-1]
        asyncio.run(work())
        (question,) = client.get(path).json()["questions"]
        answer = question["answer"]
        assert all(q["waiting"] and q["answer"] is None for q in chat.on_screen)
        # Asked, a sentence, the next model starts anew, its sentence, and two that are not proven.
        assert [len(q["so_far"]) for q in chat.on_screen] == [0, 1, 0, 1, 1, 1]
        assert chat.on_screen[-1]["so_far"] == answer["statements"]
        assert [step["kind"] for step in question["steps"]] == [
            "opened", "asked", "found", "found", "next_model", "left_out",
        ]  # fmt: skip
        assert (question["steps"][0]["pages"], question["so_far"]) == (3, [])
        assert (question["waiting"], question["outdated"]) == (False, False)
        assert (answer["verdict"], answer["left_out"], len(answer["look_at"])) == ("partly", 2, 1)
        assert answer["leaves"] == [{"words": "the room", "why": "not_found"}]
        (statement,) = answer["statements"]
        on_page, worked_out = statement["quotes"]
        assert answer["clauses"] == ["4.1"]  # the working names it, so it can be read as well
        assert on_page["page"]["page_id"] == answer["look_at"][0]
        assert on_page["page"]["box"]["y0"] == 500  # the eighth row of the bill
        assert (on_page["compare"], worked_out["page"], worked_out["clause_id"]) == (
            False, None, None,
        )  # fmt: skip
        assert len(chat.seen) == 3
        assert all(image.startswith(b"\x89PNG") for image in chat.seen)

        client.post(path, json={"question": "And why?"})
        asyncio.run(work())
        assert [exchange.question for exchange in chat.earlier] == ["What about the room?"]
        client.post(path, json={"question": "And now?"})
        asyncio.run(work_without_a_model())
        last = client.get(path).json()["questions"][-1]
        assert (last["waiting"], last["answer"]) == (False, None)  # nobody waits for nothing
        history = client.get(f"{claim}/audit").json()["entries"]
    assert [entry["event_type"] for entry in history] == ["draft_decision", "claim_received"]
