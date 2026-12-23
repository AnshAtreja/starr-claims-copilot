"""The check of a running copy: how it asks, and how it scores what comes back."""

import base64
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx2
import pytest

from claims_core.contract import FraudFlag
from claims_evals.dataset import Gold, PackClaim
from claims_evals.live import LIMIT_S, Answer, ask, line, summary

GOLD = Gold(
    {"patient_name": "Asha Bhide", "admission_date": "2026-11-02", "discharge_date": "2026-11-05",
     "diagnosis": "Dengue fever", "total_billed": "52000"},
    "partial", 41000, "Room rent above the limit", ("2.1",),
)  # fmt: skip
RIGHT: dict[str, Any] = {
    "decision": "partial", "payable_amount": 41000,
    "fields": dict(GOLD.fields) | {"total_billed": 52000}, "fraud_flags": [],
}  # fmt: skip


@pytest.fixture
def claim(tmp_path: Path) -> PackClaim:
    page = tmp_path / "bill.pdf"
    page.write_bytes(b"%PDF made up")
    return PackClaim("CLM-T1", "SH-12345", (page,), GOLD, frozenset())


def server(*statuses: dict[str, Any]) -> tuple[httpx2.Client, list[httpx2.Request]]:
    """Accepts a claim, then answers with one status after another; the last one stays."""
    seen: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        if request.method == "POST":
            return httpx2.Response(200, json={"status_url": "https://claims.test/status/1"})
        return httpx2.Response(200, json=statuses[min(len(seen) - 2, len(statuses) - 1)])

    client = httpx2.Client(base_url="https://claims.test", transport=httpx2.MockTransport(handle))
    return client, seen


def ticking() -> Callable[[], float]:
    now = iter(range(0, 100_000, 5))
    return lambda: float(next(now))


def test_it_sends_the_files_and_waits_for_the_result(claim: PackClaim) -> None:
    client, seen = server(
        {"status": "queued", "result": None}, {"status": "processing", "result": None},
        {"status": "ready", "result": RIGHT},
    )  # fmt: skip
    answer = ask(client, claim, clock=ticking(), sleep=lambda _: None)
    body = json.loads(seen[0].content)
    assert (body["claim_id"], body["policy_number"]) == ("CLM-T1", "SH-12345")
    assert base64.b64decode(body["files"][0]["content"]) == b"%PDF made up"
    assert [request.method for request in seen] == ["POST", "GET", "GET", "GET"]
    assert "as expected, 5/5 fields" in line(answer)


def test_a_claim_that_never_finishes_counts_as_wrong(claim: PackClaim) -> None:
    client, _ = server({"status": "processing", "result": None})
    answer = ask(client, claim, clock=ticking(), sleep=lambda _: None)
    assert answer.result is None
    assert answer.seconds >= LIMIT_S
    assert "no result" in line(answer)
    assert "decisions 0/1, amounts 0/1, field F1 0.000" in summary([answer])


def test_what_is_wrong_is_named(claim: PackClaim) -> None:
    fields = RIGHT["fields"] | {"diagnosis": None}
    wrong = RIGHT | {"payable_amount": 40000, "fields": fields, "fraud_flags": ["total_mismatch"]}
    said = line(Answer(claim, 6.0, wrong))
    assert "EXPECTED partial 41000" in said
    assert "4/5 fields" in said
    assert "FALSE ALARM total_mismatch" in said


def test_the_summary_counts_flags_over_all_claims(claim: PackClaim) -> None:
    other = PackClaim(
        "CLM-T2", "SH-12345", claim.files, None, frozenset({FraudFlag.DUPLICATE_BILL})
    )
    said = summary([
        Answer(claim, 4.0, RIGHT),
        Answer(other, 8.0, RIGHT | {"fraud_flags": ["duplicate_bill"]}),
    ])  # fmt: skip
    assert "2 claims, 6.0 s each on average, the slowest 8.0 s (CLM-T2), 0 without" in said
    assert "decisions 1/1, amounts 1/1, field F1 1.000" in said
    assert "1 of 1 found, 0 false alarms" in said
