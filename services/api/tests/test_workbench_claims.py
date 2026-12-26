"""The queue, uploads and retries over HTTP."""

import io
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image

from claims_core.contract import Decision, FraudFlag
from claims_infra.db.read_again import BadFile, fail_claim
from claims_infra.errors import FileProblem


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
    assert queue["counts"] == {"open": 2, "processing": 1, "decided": 0}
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
    assert [(e["event_type"], e["actor"], e["intact"]) for e in history] == [
        ("claim_received", "Asha Bhide", True)
    ]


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
    history = workbench.client.get(f"/api/claims/{claim_id}/audit").json()
    assert history[-1]["event_type"] == "processing_failed"
    assert (history[-1]["payload"], history[-1]["intact"]) == ({"problem": "locked"}, True)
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
    event = workbench.client.get(f"/api/claims/{claim_id}/audit").json()[-1]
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


def test_the_metrics_count_first_decisions_and_why_drafts_were_changed(workbench: Any) -> None:
    workbench.sign_in("nisha")
    why = {"reason": "The hospital confirmed the room rate", "reason_code": "misread"}
    claims = [workbench.claim(f"CLM-T{n}") for n in range(1, 4)]
    workbench.claim("CLM-T4", Decision.QUERY)
    decisions = [{"action": "pay", "amount": "83767"}, {"action": "pay", "amount": "90000", **why}]
    for claim_id, body in zip(claims, decisions, strict=False):
        workbench.client.post(f"/api/claims/{claim_id}/open")
        assert workbench.client.post(f"/api/claims/{claim_id}/decisions", json=body).is_success
    workbench.run(lambda conn: conn.execute(
        "update claims set created_at = created_at - interval '3 hours'"
        " where external_id in ('CLM-T1', 'CLM-T2')"
    ))  # fmt: skip
    found = workbench.client.get("/api/metrics").json()
    assert (found["received"], found["queries"], found["waiting"]) == (4, 1, 2)
    assert (found["late"], found["turnaround_target_days"]) == (0, 4)
    assert found["decided_by_kind"] == {"accepted": 1, "settled": 0, "overridden": 1}
    assert found["turnaround_s"] == pytest.approx(3 * 3600, abs=60)
    assert found["handling_s"] == pytest.approx(0, abs=60)
    assert found["reasons"] == {"misread": 1}
    assert found["cost_per_claim_inr"] == "0.00"
    assert len(found["daily"]) == 30
    assert sum(day["decided"] for day in found["daily"]) == 2


def test_an_answer_that_was_already_known_costs_nothing(workbench: Any) -> None:
    workbench.sign_in("nisha")
    claim_id = workbench.claim("CLM-T1")
    for outcome in ("ok", "cache_hit"):  # both rows carry the price of the first call
        workbench.run(lambda conn, outcome=outcome: conn.execute(
            "insert into llm_calls (claim_id, task, model, region, prompt_version, outcome,"
            " cost_usd, latency_ms) values (%s, 'interpret_clause', 'm', 'r', 'v1', %s, 0.01, 1)",
            (claim_id, outcome),
        ))  # fmt: skip
    assert workbench.client.get("/api/metrics").json()["cost_per_claim_inr"] == "0.88"


def test_metrics_of_an_empty_database_are_empty_not_an_error(workbench: Any) -> None:
    workbench.sign_in()
    found = workbench.client.get("/api/metrics", params={"days": 7}).json()
    assert (found["received"], found["turnaround_s"], found["cost_per_claim_inr"]) == (
        0,
        None,
        None,
    )


def test_a_supervisor_can_check_that_no_event_was_changed(workbench: Any) -> None:
    workbench.claim()
    workbench.sign_in("asha")
    assert workbench.client.get("/api/audit/check").status_code == 403
    workbench.sign_in("nisha")
    whole = workbench.client.get("/api/audit/check").json()
    # three accounts added, two events of the claim, two people signed in
    assert (whole["events"], whole["first_broken"]) == (7, None)

    async def tamper(conn: Any) -> None:
        await conn.execute("alter table audit_events disable trigger audit_events_no_update")
        await conn.execute("update audit_events set actor = 'user:somebody else' where id = 2")
        await conn.execute("alter table audit_events enable trigger audit_events_no_update")

    workbench.run(tamper)
    assert workbench.client.get("/api/audit/check").json()["first_broken"] == 2
