"""A claim as the brief describes it: its files are links, and the worker downloads them.

Real Postgres, API, worker and OCR; only the client's file server is a stand-in. Which links may be
followed at all is tested beside the download code.
"""

import asyncio
from collections import Counter
from collections.abc import Callable, Mapping
from contextlib import AbstractAsyncContextManager
from datetime import date
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

import httpx2
import pytest
from fastapi.testclient import TestClient

from claims_api.main import create_app
from claims_evals.papers import Papers, Room, draw_claim
from claims_infra.db.bills_repo import PostgresBillRegister
from claims_infra.db.claims_repo import PROCESS_CLAIM
from claims_infra.db.pool import Pool
from claims_infra.documents.ocr import TesseractOcr
from claims_infra.download import DownloadError, download
from claims_infra.queue import JobQueue
from claims_infra.rulesets import load_rulebook
from claims_infra.settings import Settings
from claims_infra.storage import LocalStorage
from claims_worker import intake
from claims_worker.calls import ClaimCallSink
from claims_worker.context import Deps
from claims_worker.process import WorkerContext, process_claim

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]

BOOK = load_rulebook(Path(__file__).resolve().parents[2] / "rulesets")
PAPERS = Papers(
    id="L1", patient="Ravi Kumar", born=date(1980, 5, 1), sum_insured=500000,
    hospital="City Care Hospital", admitted=date(2026, 11, 10), discharged=date(2026, 11, 12),
    diagnosis="Acute gastroenteritis (A09)", procedure="Medical management",
    room=Room(type="General ward", rate=2000, days=2),
    bill=(("Room rent", 4000), ("Consultation charges", 1500)),
)  # fmt: skip
LINKS = [  # to the bill, the discharge summary and the card
    "https://files.example/L1/bill/scan.png?signature=a%2Fb%3D",  # signed, as file stores do it
    "http://files.example/L1/summary/scan.png",  # leads to https, and has the same name
    "https://files.example/L1/card",  # does not say what kind of file it is
]


class FileServer:
    """Sends http on to https, and is out of order the first time the card is asked for."""

    def __init__(self, files: Mapping[str, bytes]) -> None:
        self.files, self.sent, self.out_of_order = files, Counter[str](), True

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.scheme == "http":
            there = str(request.url.copy_with(scheme="https"))
            return httpx2.Response(301, headers={"location": there})
        path = request.url.path
        if path.endswith("/card") and self.out_of_order:
            self.out_of_order = False
            return httpx2.Response(503)
        self.sent[path] += 1
        return httpx2.Response(200, content=self.files[path])


async def on_the_internet(host: str, port: int) -> list[str]:
    return ["93.184.216.34"]


async def work_one_job(settings: Settings, pool: Pool, server: FileServer) -> None:
    queue = JobQueue(pool, [PROCESS_CLAIM], owner="test")
    job = await queue.lease()
    assert job is not None
    network = httpx2.MockTransport(server)
    async with httpx2.AsyncClient(transport=network, trust_env=False) as client:
        deps = Deps(TesseractOcr(), None, BOOK, PostgresBillRegister(pool))
        storage = LocalStorage(Path(settings.storage_local_root))
        ctx = WorkerContext(pool, storage, client, deps, ClaimCallSink(), settings)
        with pytest.raises(DownloadError, match="HTTP 503"):
            await process_claim(job, ctx)
        await process_claim(job, ctx)  # the queue tries again after an error that may pass
    await queue.complete(job)


def test_a_claim_sent_as_links_is_downloaded_once_and_read(
    database_url: str, db: PoolFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = Settings(
        _env_file=None, database_url=database_url, storage_local_root=str(tmp_path),
        public_base_url="https://claims.example", eval_hook_enabled=True,
    )  # fmt: skip
    body = {
        "claim_id": "CLM-L1", "policy_number": PAPERS.policy_number, "files": LINKS,
        "network": True,
    }  # fmt: skip
    pages = [file.data for file in draw_claim(PAPERS, "Starr Smart Health")]
    server = FileServer(dict(zip((urlsplit(link).path for link in LINKS), pages, strict=True)))
    monkeypatch.setattr(intake, "download", partial(download, resolver=on_the_internet))

    async def work() -> None:
        async with db() as pool:
            await work_one_job(settings, pool, server)

    with TestClient(create_app(settings)) as client:
        accepted = client.post("/api/eval/claims", json=body)
        assert accepted.status_code == 200
        assert set(accepted.json()) == {"status_url"}
        asyncio.run(work())
        answer = client.get(urlsplit(accepted.json()["status_url"]).path).json()

    assert answer == {
        "status": "ready",
        "result": {
            "decision": "approve",
            "payable_amount": 5500,
            "fields": {
                "patient_name": "Ravi Kumar",
                "admission_date": "2026-11-10",
                "discharge_date": "2026-11-12",
                "diagnosis": "Acute gastroenteritis",
                "total_billed": 5500,
            },
            "fraud_flags": [],
            "claim_type": "inpatient",
        },
    }
    assert dict(server.sent) == {urlsplit(link).path: 1 for link in LINKS}
