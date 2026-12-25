"""A claim with a bill and a discharge summary in Hindi: in through the eval hook, out in English,
and in the workbench beside the words as they stand on the page.

Real Postgres, storage, API and pipeline; the two models are scripted. How well a model reads Hindi
is measured by the evals (make eval-hindi).
"""

import asyncio
import base64
import io
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from claims_api.main import create_app
from claims_api.workbench.demo_users import DEMO_USERS
from claims_core.contract import DocType
from claims_core.hindi.reading import Charge, HindiPage, Written
from claims_core.ocr import Box, OcrPage
from claims_core.readings import PageReading, WrittenLine, reading_from_text
from claims_infra.db.bills_repo import PostgresBillRegister
from claims_infra.db.claims_repo import PROCESS_CLAIM
from claims_infra.db.pool import Pool
from claims_infra.queue import JobQueue
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage
from claims_worker.calls import ClaimCallSink
from claims_worker.context import Deps
from claims_worker.process import WorkerContext, process_claim

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]

BOOK = load_rulebook(Path(__file__).resolve().parents[2] / "rulesets")
PAGES = {600: DocType.BILL, 640: DocType.DISCHARGE_SUMMARY, 680: DocType.ID_CARD}  # by width

STAY = {
    "patient_name": "सुनील जोशी", "hospital": "जीवन ज्योति अस्पताल", "admission_date": "१२/११/२०२६",
    "discharge_date": "१४/११/२०२६",
}  # fmt: skip
CARD = {"member_name": "Suneel Joshi", "policy_number": "SH-1", "plan": "Starr Smart Health",
        "dob": "1968-04-02", "sum_insured": "5,00,000"}  # fmt: skip
CHARGES = (("दवाइयाँ", "४,५००"), ("दस्ताने", "५००"))
READ = {
    DocType.BILL: reading_from_text("", DocType.BILL, {**STAY, "printed_total": "५,०००"}, CHARGES),
    DocType.DISCHARGE_SUMMARY: reading_from_text(
        "", DocType.DISCHARGE_SUMMARY, {**STAY, "diagnosis": "डेंगू बुखार"}
    ),
    DocType.ID_CARD: reading_from_text("", DocType.ID_CARD, CARD),
}
ENGLISH = {
    "सुनील जोशी": "Sunil Joshi", "जीवन ज्योति अस्पताल": "Jeevan Jyoti Hospital",
    "डेंगू बुखार": "Dengue fever", "दवाइयाँ": "Medicines", "दस्ताने": "Medicine for the hands",
}  # fmt: skip
HERE = Box(60, 300, 540, 340)


class NoOcr:
    engine = "none"

    def read(self, image: bytes) -> OcrPage:
        with Image.open(io.BytesIO(image)) as page:
            return OcrPage(*page.size, (), self.engine)


class FirstModel:
    """Copies every page as it stands."""

    async def classify(self, page_id: str, image: bytes) -> DocType:
        with Image.open(io.BytesIO(image)) as page:
            return PAGES[page.width]

    async def read(
        self, page_id: str, image: bytes, doc_type: DocType, *, reread: bool = False
    ) -> PageReading:
        read = READ[doc_type]
        return PageReading(page_id, doc_type, read.fields, read.line_items)


class SecondModel:
    """Copies the pages in Hindi as well, and gets the English of the gloves wrong."""

    async def read(self, page_id: str, image: bytes, doc_type: DocType) -> HindiPage:
        read = READ[doc_type]
        fields = {n: Written(f.raw, ENGLISH.get(f.raw)) for n, f in read.fields.items()}
        charges = tuple(
            Charge(Written(i.description, ENGLISH[i.description]), i.raw_amount)
            for i in read.line_items
        )
        return HindiPage(fields, charges, (WrittenLine("दस्ताने ५००", "Gloves 500", HERE),))


def page(width: int) -> str:
    buffer = io.BytesIO()
    Image.new("RGB", (width, 800), "white").save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


async def work_one_job(settings: Settings, pool: Pool) -> None:
    queue = JobQueue(pool, [PROCESS_CLAIM], owner="test")
    job = await queue.lease()
    assert job is not None
    async with httpx2.AsyncClient(trust_env=False) as client:
        deps = Deps(NoOcr(), FirstModel(), BOOK, PostgresBillRegister(pool), hindi=SecondModel())
        storage = LocalStorage(Path(settings.storage_local_root))
        await process_claim(
            job, WorkerContext(pool, storage, client, deps, ClaimCallSink(), settings)
        )
    await queue.complete(job)


@pytest.fixture
def seen(database_url: str, db: PoolFactory, tmp_path: Path) -> tuple[Any, Any]:
    """The claim as the eval hook gives it back, and as the workbench shows it."""
    settings = Settings(
        _env_file=None, database_url=database_url, storage_local_root=str(tmp_path),
        public_base_url="https://claims.example", eval_hook_enabled=True, seed_demo_users=True,
    )  # fmt: skip
    body = {"claim_id": "CLM-H1", "policy_number": "SH-1", "files": [page(w) for w in PAGES],
            "network": True}  # fmt: skip

    async def work() -> None:
        async with db() as pool:
            await work_one_job(settings, pool)

    username, _, _, password = DEMO_USERS[0]
    with TestClient(create_app(settings), base_url="https://claims.example") as client:
        path = urlsplit(client.post("/api/eval/claims", json=body).json()["status_url"]).path
        asyncio.run(work())
        client.post("/api/session", json={"username": username, "password": password})
        (row,) = client.get("/api/claims").json()["items"]
        return client.get(path).json(), client.get(f"/api/claims/{row['id']}").json()


def test_the_hook_gives_a_claim_in_hindi_back_in_english(seen: tuple[Any, Any]) -> None:
    status, _ = seen
    assert status["status"] == "ready"
    assert status["result"] == {
        "decision": "partial",
        "payable_amount": 4_500,  # the gloves are never paid (clause 5.1)
        "fields": {
            "patient_name": "Suneel Joshi",  # as the ID card spells it
            "admission_date": "2026-11-12",
            "discharge_date": "2026-11-14",
            "diagnosis": "Dengue fever",
            "total_billed": 5_000,
        },
        "fraud_flags": [],
        "claim_type": "inpatient",
    }


def test_the_workbench_shows_the_words_on_the_page_beside_the_english(
    seen: tuple[Any, Any],
) -> None:
    _, claim = seen
    bill, _, card = claim["pages"]
    source = {"page_id": bill["id"], "box": {"x0": 60, "y0": 300, "x1": 540, "y1": 340}}
    assert bill["lines"] == [{"written": "दस्ताने ५००", "english": "Gloves 500", "source": source}]
    assert card["lines"] == []

    fields = {field["name"]: field for field in claim["fields"]}
    assert fields["patient_name"]["written"] == "सुनील जोशी"
    assert (fields["diagnosis"]["value"], fields["diagnosis"]["written"]) == (
        "Dengue fever", "डेंगू बुखार",
    )  # fmt: skip
    assert (fields["icd10"]["value"], fields["icd10"]["written"]) == (None, None)
    assert fields["policy_number"]["written"] is None  # in Latin letters on every page

    lines = claim["adjudication"]["lines"]
    assert [(n["description"], n["written"], n["needs_a_look"]) for n in lines] == [
        ("Medicines", "दवाइयाँ", False),
        ("Gloves", "दस्ताने", True),  # the model called them a medicine: our word list counts
    ]
    assert lines[1]["source"] == source
