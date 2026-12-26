"""The queue, uploads and retries over HTTP."""

import io
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from psycopg.types.json import Jsonb

from claims_api.main import create_app
from claims_core.contract import Decision, FraudFlag
from claims_infra.db.audit import append_event
from claims_infra.db.read_again import BadFile, fail_claim
from claims_infra.errors import FileProblem
from claims_infra.settings import Settings


def scan() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (360, 480), "white").save(buffer, format="PDF", resolution=72)
    return buffer.getvalue()


SCAN = scan()


def upload(workbench: Any, *files: tuple[str, bytes], **form: str) -> Any:
    form = {"claim_id": "CLM-T9", "policy_number": "STH2409318", **form}
    return workbench.client.post("/api/claims", data=form, files=[("files", f) for f in files])


def test_the_queue_shows_what_waits_with_its_draft_and_flags(workbench: Any) -> None:
    workbench.sign_in()
    workbench.claim("CLM-T1", Decision.QUERY, flags=(FraudFlag.DUPLICATE_BILL,))
    workbench.claim("CLM-T2")
    workbench.claim("CLM-T3", decision=None)
    queue = workbench.client.get("/api/claims").json()
    assert queue["counts"] == {"open": 2, "processing": 1, "decided": 0, "deleted": 0}
    first, second = queue["items"]
    assert (first["external_id"], first["flags"]) == ("CLM-T1", ["duplicate_bill"])
    assert (second["draft_decision"], second["draft_payable"], second["billed"]) == (
        "partial", "83767.00", "139300",
    )  # fmt: skip
    flagged = workbench.client.get("/api/claims", params={"flagged": True, "draft": "query"})
    assert [item["external_id"] for item in flagged.json()["items"]] == ["CLM-T1"]


def test_a_claim_that_has_waited_longer_than_the_target_is_late(workbench: Any) -> None:
    workbench.sign_in()
    workbench.claim("CLM-T1")
    workbench.claim("CLM-T2")
    workbench.run(lambda conn: conn.execute(
        "update claims set created_at = now() - interval '4 days 1 minute'"
        " where external_id = 'CLM-T1'"
    ))  # fmt: skip
    items = workbench.client.get("/api/claims").json()["items"]
    assert [(item["external_id"], item["late"]) for item in items] == [
        ("CLM-T1", True), ("CLM-T2", False),
    ]  # fmt: skip


def test_the_next_claim_fits_the_officers_filter_and_is_then_in_review_with_them(
    workbench: Any,
) -> None:
    first, query = workbench.claim("CLM-T1"), workbench.claim("CLM-T2", Decision.QUERY)
    assert workbench.client.post("/api/claims/next", json={}).status_code == 401
    workbench.sign_in()

    def ask(**among: Any) -> str | None:
        found: str | None = workbench.client.post("/api/claims/next", json=among).json()["id"]
        return found

    assert ask(flagged=True) is None
    assert ask(draft="query") == str(query)
    assert [ask(), ask()] == [str(first), None]
    claim = workbench.client.get(f"/api/claims/{first}").json()
    assert (claim["status"], claim["reviewer"]) == ("in_review", "Asha Bhide")


def test_a_value_that_was_hard_to_read_is_pointed_out(workbench: Any) -> None:
    workbench.sign_in()
    ids = [workbench.claim("CLM-T1", confidence=c) for c in (0.8, 0.6)]
    claims = [workbench.client.get(f"/api/claims/{claim_id}").json() for claim_id in ids]
    assert [claim["fields"][0]["needs_a_look"] for claim in claims] == [False, True]


def test_uploaded_files_become_a_claim_in_the_officers_name(workbench: Any) -> None:
    workbench.sign_in()
    files = (("bill.pdf", SCAN), ("../card.pdf", SCAN))
    first = upload(workbench, *files, network="true")
    assert (first.status_code, first.json()["created"]) == (201, True)
    again = upload(workbench, *files, network="true")
    assert again.json() == {"id": first.json()["id"], "created": False}
    (claim,) = workbench.rows("select source, network, status from claims")
    assert claim == {"source": "upload", "network": True, "status": "received"}
    names = [
        row["name"] for row in workbench.rows("select name from claim_files order by position")
    ]
    assert names == ["bill.pdf", "card.pdf"]
    history = workbench.client.get(f"/api/claims/{first.json()['id']}/audit").json()
    assert [(e["event_type"], e["actor"], e["intact"]) for e in history["entries"]] == [
        ("claim_received", "Asha Bhide", True)
    ]
    assert history["has_earlier"] is False


def test_a_long_history_comes_in_parts_the_latest_first(workbench: Any) -> None:
    claim_id = workbench.claim()  # leaves two entries
    path = f"/api/claims/{claim_id}/audit"

    async def add_entries(conn: Any) -> None:
        for n in range(10):
            await append_event(
                conn, actor="system:test", event_type="test", payload={"n": n}, claim_id=claim_id
            )

    workbench.run(add_entries)
    assert workbench.client.get(path).status_code == 401
    workbench.sign_in()
    latest = workbench.client.get(path).json()
    assert [entry["payload"]["n"] for entry in latest["entries"]] == list(reversed(range(10)))
    assert latest["has_earlier"] is True
    last = latest["entries"][-1]["id"]
    earlier = workbench.client.get(path, params={"before": last}).json()
    assert [entry["event_type"] for entry in earlier["entries"]] == [
        "draft_decision", "claim_received",
    ]  # fmt: skip
    assert earlier["has_earlier"] is False


def test_an_old_entry_about_the_chat_is_not_in_the_history(workbench: Any) -> None:
    claim_id = workbench.claim()

    async def add_entries(conn: Any) -> None:
        for kind in ("question_asked", "question_answered", "question_unanswered"):
            await append_event(
                conn, actor="system:test", event_type=kind, payload={}, claim_id=claim_id
            )

    workbench.run(add_entries)
    workbench.sign_in()
    history = workbench.client.get(f"/api/claims/{claim_id}/audit").json()
    assert [entry["event_type"] for entry in history["entries"]] == [
        "draft_decision", "claim_received",
    ]  # fmt: skip


def test_spaces_around_an_id_are_dropped_and_spaces_alone_are_no_id(workbench: Any) -> None:
    workbench.sign_in()
    scan = ("bill.pdf", SCAN)
    assert upload(workbench, scan, claim_id="   ").status_code == 422
    assert upload(workbench, scan, claim_id=" CLM-T9 ").status_code == 201
    assert workbench.rows("select external_id from claims") == [{"external_id": "CLM-T9"}]


@pytest.mark.parametrize(
    ("files", "words"),
    [
        ([("notes.txt", b"hello")], "notes.txt is not a PDF"),
        ([("a.pdf", SCAN)] * 4, "at most 3"),
        ([("a.pdf", SCAN), ("b.pdf", b"%PDF" + b"0" * 1024 * 1024)], "b.pdf is larger than 1 MB"),
    ],
)
def test_files_the_copilot_cannot_read_are_refused(
    workbench: Any, files: list[tuple[str, bytes]], words: str
) -> None:
    workbench.sign_in()
    refused = upload(workbench, *files)
    assert refused.status_code == 422
    (problem,) = refused.json()["detail"]
    assert problem["loc"][-1] == "files"  # where the form shows it
    assert words in problem["msg"]
    assert workbench.rows("select 1 from claims") == []


def test_no_claim_is_taken_in_while_the_disk_is_nearly_full(settings: Any, request: Any) -> None:
    settings.eval_hook_enabled = True
    settings.storage_keep_free_mb = 10**9  # no disk has as much
    workbench = request.getfixturevalue("workbench")
    workbench.sign_in()
    by_link = {"claim_id": "CLM-T1", "policy_number": "P", "files": ["https://files.test/a.pdf"]}
    for refused in (
        upload(workbench, ("bill.pdf", SCAN)),
        workbench.client.post("/api/eval/claims", json=by_link),
    ):
        assert refused.status_code == 503
        assert "disk is nearly full" in refused.json()["detail"]
    assert workbench.rows("select 1 from claims") == []


def test_what_does_not_exist_is_404(workbench: Any) -> None:
    workbench.sign_in()
    claim_id = workbench.claim()
    client = workbench.client
    assert client.get(f"/api/claims/{uuid4()}").status_code == 404
    assert client.post(f"/api/claims/{uuid4()}/open").status_code == 404
    assert client.get(f"/api/claims/{claim_id}/pages/{uuid4()}/image").status_code == 404


def test_a_page_of_the_queue_is_as_long_as_the_officer_wants(workbench: Any) -> None:
    workbench.sign_in()
    for number in range(3):
        workbench.claim(f"CLM-T{number}")

    def ids(query: str) -> list[str]:
        page = workbench.client.get(f"/api/claims?{query}").json()
        assert page["total"] == 3
        return [item["external_id"] for item in page["items"]]

    assert ids("") == ["CLM-T0", "CLM-T1", "CLM-T2"]
    assert ids("page_size=2") == ["CLM-T0", "CLM-T1"]
    assert ids("page_size=2&page=2") == ["CLM-T2"]
    for wrong in (0, 101):
        assert workbench.client.get(f"/api/claims?page_size={wrong}").status_code == 422


def test_a_failed_claim_is_processed_again_on_request(workbench: Any) -> None:
    workbench.sign_in()
    claim_id = workbench.claim(decision=None)
    retry = f"/api/claims/{claim_id}/retry"
    assert workbench.client.post(retry).status_code == 409  # it has not failed
    bad_file = BadFile("bill.pdf", FileProblem.LOCKED)
    why = "DocumentError: unreadable PDF: Failed to load document"  # for operators
    workbench.run(lambda conn: fail_claim(conn, claim_id, error=why, bad_file=bad_file))
    failed = workbench.client.get(f"/api/claims/{claim_id}")
    assert failed.json()["bad_file"] == {"name": "bill.pdf", "problem": "locked"}
    assert "Failed to load" not in failed.text
    last = workbench.client.get(f"/api/claims/{claim_id}/audit").json()["entries"][0]
    assert last["event_type"] == "processing_failed"
    assert (last["payload"], last["intact"]) == ({"problem": "locked"}, True)
    assert workbench.client.post(retry).status_code == 204
    claim = workbench.client.get(f"/api/claims/{claim_id}").json()
    assert (claim["status"], claim["bad_file"]) == ("received", None)
    assert workbench.client.post(f"/api/claims/{uuid4()}/retry").status_code == 404


def test_the_officer_says_whether_the_hospital_is_in_the_network(workbench: Any) -> None:
    claim_id = workbench.claim()
    answer = f"/api/claims/{claim_id}/network"
    assert workbench.client.put(answer, json={"network": False}).status_code == 401
    workbench.sign_in()
    assert workbench.client.put(answer, json={}).status_code == 422
    refused = workbench.client.put(answer, json={"network": False})  # the worker still has it
    assert (refused.status_code, "waits for a decision" in refused.text) == (409, True)

    workbench.run(lambda conn: conn.execute("update jobs set status = 'done'"))
    assert workbench.client.put(answer, json={"network": False}).status_code == 204
    claim = workbench.client.get(f"/api/claims/{claim_id}").json()
    assert (claim["status"], claim["draft"]) == ("received", None)  # until it is worked out again
    assert (claim["network"], claim["network_from"]) == (False, "officer")
    event = workbench.client.get(f"/api/claims/{claim_id}/audit").json()["entries"][0]
    assert (event["event_type"], event["actor"]) == ("network_set", "Asha Bhide")
    assert workbench.client.put(answer, json={"network": True}).status_code == 409


def test_the_claim_type_is_shown_once_the_claim_has_been_read(workbench: Any) -> None:
    workbench.sign_in()
    read, unread = workbench.claim("CLM-T1"), workbench.claim("CLM-T2", decision=None)
    (item,) = workbench.client.get("/api/claims").json()["items"]
    assert item["claim_type"] == "inpatient"
    types = [
        workbench.client.get(f"/api/claims/{claim_id}").json()["claim_type"]
        for claim_id in (read, unread)
    ]
    assert types == ["inpatient", None]


def test_a_deleted_claim_leaves_the_lists_but_nothing_is_erased(workbench: Any) -> None:
    claim_id = workbench.claim("CLM-T1", flags=(FraudFlag.TOTAL_MISMATCH,))
    path = f"/api/claims/{claim_id}"
    client = workbench.client
    assert client.post(f"{path}/delete", json={"reason": "Twice"}).status_code == 401
    workbench.sign_in()
    assert client.post(f"{path}/delete", json={"reason": "  "}).status_code == 422
    assert client.post(f"{path}/restore").status_code == 409  # it is not deleted
    assert client.post(f"{path}/delete", json={"reason": " Uploaded twice "}).status_code == 204

    def listed(view: str) -> list[str]:
        page = client.get("/api/claims", params={"view": view}).json()
        assert page["counts"][view] == page["total"]
        return [item["external_id"] for item in page["items"]]

    assert (listed("open"), listed("deleted")) == ([], ["CLM-T1"])
    assert client.post("/api/claims/next", json={}).json()["id"] is None
    found = client.get("/api/metrics").json()
    assert (found["waiting"], found["drafted"], found["flagged"], found["flags"]) == (0, 0, 0, [])
    assert found["received"] == 1  # it did come in
    assert client.post(f"{path}/delete", json={"reason": "Again"}).status_code == 409
    decision = {"action": "pay", "amount": "83767", "checked_flags": ["total_mismatch"]}
    assert client.post(f"{path}/decisions", json=decision).status_code == 409
    assert client.get(path).json()["status"] == "deleted"  # who has its address can still see it

    assert client.post(f"{path}/restore").status_code == 204
    assert (listed("open"), listed("deleted")) == (["CLM-T1"], [])
    events = client.get(f"{path}/audit").json()["entries"]
    assert [event["event_type"] for event in events][:2] == ["claim_restored", "claim_deleted"]
    assert events[1]["payload"] == {"reason": "Uploaded twice", "status": "ready"}
    assert all(event["intact"] for event in events)


def test_a_claim_that_was_decided_or_is_being_read_cannot_be_deleted(workbench: Any) -> None:
    workbench.sign_in()
    decided, read = workbench.claim("CLM-T1"), workbench.claim("CLM-T2", decision=None)
    decision = {"action": "pay", "amount": "83767"}
    assert workbench.client.post(f"/api/claims/{decided}/decisions", json=decision).is_success
    for claim_id in (decided, read, uuid4()):
        refused = workbench.client.post(f"/api/claims/{claim_id}/delete", json={"reason": "Why"})
        assert refused.status_code == 409
    workbench.run(lambda conn: fail_claim(conn, read, error="unreadable PDF"))
    gone = workbench.client.post(f"/api/claims/{read}/delete", json={"reason": "Wrong file"})
    assert gone.status_code == 204
    assert workbench.client.post(f"/api/claims/{read}/restore").status_code == 204
    assert workbench.client.get(f"/api/claims/{read}").json()["status"] == "failed"  # as it was


def test_whoever_sent_a_claim_gets_its_result_also_when_it_is_deleted(
    workbench: Any, settings: Settings
) -> None:
    claim_id = workbench.claim("CLM-T1")
    names = ("patient_name", "admission_date", "discharge_date", "diagnosis", "total_billed")
    result = Jsonb({"fields": dict.fromkeys(names)})
    workbench.run(lambda conn: conn.execute("update claims set result = result || %s", (result,)))
    app = create_app(settings.model_copy(update={"eval_hook_enabled": True}))
    with TestClient(app, base_url="https://claims.example") as client:
        before = client.get(f"/api/eval/claims/{claim_id}").json()
        assert (before["status"], before["result"]["payable_amount"]) == ("ready", 83767)
        workbench.sign_in()
        deleted = workbench.client.post(f"/api/claims/{claim_id}/delete", json={"reason": "Twice"})
        assert deleted.status_code == 204
        assert client.get(f"/api/eval/claims/{claim_id}").json() == before
