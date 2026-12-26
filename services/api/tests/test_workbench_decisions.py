"""Deciding a claim over HTTP: who may, on what, and what is told when it is refused."""

from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest

from claims_core.contract import Decision, FraudFlag

WHY = {"reason": "The hospital confirmed the room rate", "reason_code": "misread"}


def decide(workbench: Any, claim_id: UUID, **body: Any) -> Any:
    return workbench.client.post(f"/api/claims/{claim_id}/decisions", json=body)


def refusals(response: Any) -> dict[str, str]:
    assert response.status_code == 422, response.text
    return {problem["loc"][-1]: problem["msg"] for problem in response.json()["detail"]}


def test_accepting_the_draft_records_who_did_it_and_queues_it_for_the_core(workbench: Any) -> None:
    workbench.sign_in()
    claim_id = workbench.claim()
    response = decide(workbench, claim_id, action="pay", amount="83767")
    assert response.status_code == 201
    detail = workbench.client.get(f"/api/claims/{claim_id}").json()
    assert detail["status"] == "decided"
    made = detail["decision"]
    assert (made["id"], made["decided_by"]) == (response.json()["id"], "Asha Bhide")
    assert (made["decision"], made["payable"], made["kind"]) == ("partial", "83767.00", "accepted")
    assert made["reason"] == "Payable as per policy"
    (job,) = workbench.rows("select payload from jobs where kind = 'push_decision'")
    assert job["payload"]["decision_id"] == response.json()["id"]


def test_a_decision_that_the_core_never_got_is_shown_as_that(workbench: Any) -> None:
    workbench.sign_in()
    claim_id = workbench.claim()
    decide(workbench, claim_id, action="pay", amount="83767")

    def given_up() -> tuple[bool, bool]:
        (listed,) = workbench.client.get("/api/claims", params={"view": "decided"}).json()["items"]
        detail = workbench.client.get(f"/api/claims/{claim_id}").json()
        return listed["given_up"], detail["decision"]["given_up"]

    assert given_up() == (False, False)  # it is on its way
    push = "update jobs set status = 'dead' where kind = 'push_decision'"
    workbench.run(lambda conn: conn.execute(push))
    assert given_up() == (True, True)


def test_an_override_says_what_is_missing_field_by_field(workbench: Any) -> None:
    workbench.sign_in()
    claim_id = workbench.claim(decision=Decision.QUERY, flags=(FraudFlag.TOTAL_MISMATCH,))
    told = refusals(decide(workbench, claim_id, action="pay", amount="200000"))
    assert set(told) == {"amount", "reason", "reason_code", "checked_flags"}
    assert "INR 1,39,300 billed" in told["amount"]
    done = decide(workbench, claim_id, action="pay", amount="83767",
                  checked_flags=["total_mismatch"], **WHY)  # fmt: skip
    assert done.status_code == 201
    (event,) = workbench.rows("select payload from audit_events where event_type = 'decided'")
    assert event["payload"]["checked_flags"] == ["total_mismatch"]
    assert (event["payload"]["kind"], event["payload"]["reason_code"]) == ("settled", "misread")


def test_paying_more_than_the_limit_takes_a_supervisor(workbench: Any) -> None:
    claim_id = workbench.claim()
    workbench.sign_in("asha")
    assert "supervisor" in refusals(decide(workbench, claim_id, action="pay", amount="100001",
                                           **WHY))["amount"]  # fmt: skip
    workbench.sign_in("nisha")
    assert decide(workbench, claim_id, action="pay", amount="100001", **WHY).status_code == 201


def test_the_second_of_two_officers_must_look_again(workbench: Any) -> None:
    claim_id = workbench.claim()
    workbench.sign_in("asha")
    first = decide(workbench, claim_id, action="pay", amount="83767").json()["id"]
    workbench.sign_in("kiran")  # who still sees an undecided claim
    late = decide(workbench, claim_id, action="reject", **WHY)
    assert late.status_code == 409
    assert "just decided" in late.json()["detail"]
    assert decide(workbench, claim_id, action="reject", replaces=first, **WHY).status_code == 201
    rows = workbench.rows("select decision, payable, superseded from decisions order by decided_at")
    assert [(r["decision"], r["payable"], r["superseded"]) for r in rows] == [
        ("partial", Decimal(83767), True), ("reject", Decimal(0), False),
    ]  # fmt: skip


def test_a_decision_on_another_copy_of_the_claim_is_shown_and_must_be_replaced(
    workbench: Any,
) -> None:
    """The core knows one claim per id, however often the documents were sent."""
    workbench.sign_in()
    first, again = workbench.claim(), workbench.claim()
    made = decide(workbench, first, action="pay", amount="83767").json()["id"]
    seen = workbench.client.get(f"/api/claims/{again}").json()["decision"]
    assert (seen["id"], seen["on_another_copy"]) == (made, True)
    assert decide(workbench, again, action="reject", **WHY).status_code == 409
    assert decide(workbench, again, action="reject", replaces=made, **WHY).status_code == 201


def test_nobody_decides_on_a_draft_they_have_not_seen(workbench: Any) -> None:
    workbench.sign_in()
    claim_id = workbench.claim()
    late = decide(workbench, claim_id, action="pay", amount="83767", adjudication_id=str(uuid4()))
    assert late.status_code == 409
    assert "draft has changed" in late.json()["detail"]
    # A page that was open since before CR-001 does not say what it showed, and still works.
    assert decide(workbench, claim_id, action="pay", amount="83767").status_code == 201


def test_a_claim_without_a_draft_cannot_be_decided(workbench: Any) -> None:
    workbench.sign_in()
    for claim_id in (workbench.claim(decision=None), uuid4()):
        assert decide(workbench, claim_id, action="reject", **WHY).status_code == 409


@pytest.mark.parametrize(
    "body", [{"action": "approve"}, {"action": "pay", "amount": "a lot"}, {"action": "reject",
             "reason": "x" * 501}],
)  # fmt: skip
def test_a_request_that_makes_no_sense_is_refused(workbench: Any, body: dict[str, Any]) -> None:
    workbench.sign_in()
    assert decide(workbench, workbench.claim(), **body).status_code == 422
