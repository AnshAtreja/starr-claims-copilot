"""How the pilot is doing, and whether the audit trail is whole, over HTTP."""

from typing import Any
from uuid import UUID

import pytest

from claims_core.contract import Decision, FraudFlag
from claims_infra.db.read_again import fail_claim

WHY = {"reason": "The hospital confirmed the room rate", "reason_code": "misread"}


def decide(workbench: Any, claim_id: UUID, action: str, amount: str | None = None,
           flags: tuple[str, ...] = (), **why: str) -> str:  # fmt: skip
    body = {"action": action, "amount": amount, "checked_flags": flags, **why}
    made = workbench.client.post(f"/api/claims/{claim_id}/decisions", json=body)
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


def metrics(workbench: Any, days: int = 30) -> dict[str, Any]:
    found: dict[str, Any] = workbench.client.get("/api/metrics", params={"days": days}).json()
    return found


def test_what_needs_attention_is_counted_and_what_the_core_never_took_is_named(
    workbench: Any,
) -> None:
    workbench.sign_in()
    sent = [workbench.claim(f"CLM-T{n}") for n in range(1, 5)]
    for claim_id in sent:
        decide(workbench, claim_id, "pay", "83767")
    late, unread = workbench.claim("CLM-T5"), workbench.claim("CLM-T6", decision=None)

    async def go_wrong(conn: Any) -> None:
        await conn.execute(
            "update claims set created_at = now() - interval '5 days' where id = %s", (late,)
        )
        await conn.execute("update jobs set status = 'dead' where kind = 'push_decision'")
        await fail_claim(conn, unread, error="unreadable PDF")

    workbench.run(go_wrong)
    found = metrics(workbench)
    assert (found["waiting"], found["late"], found["failed"]) == (1, 1, 1)
    assert found["undelivered"] == 4
    named = [(claim["id"], claim["external_id"]) for claim in found["undelivered_claims"]]
    assert named == [(str(claim_id), f"CLM-T{n}") for n, claim_id in enumerate(sent[:3], 1)]

    workbench.claim("CLM-T6", decision=None)  # its files were sent again
    workbench.sign_in("nisha")
    decide(workbench, sent[0], "reject", **WHY, replaces=str(decision_of(workbench, sent[0])))
    found = metrics(workbench)
    assert (found["failed"], found["undelivered"]) == (0, 3)  # a new decision is on its way


def decision_of(workbench: Any, claim_id: UUID) -> str:
    return str(workbench.client.get(f"/api/claims/{claim_id}").json()["decision"]["id"])


def test_an_officer_sees_their_own_decisions_and_what_is_almost_late(workbench: Any) -> None:
    mine, theirs = workbench.claim("CLM-T1"), workbench.claim("CLM-T2")
    ages = {workbench.claim(f"CLM-T{hours}"): hours for hours in (71, 73, 95, 97)}
    workbench.sign_in("kiran")
    decide(workbench, theirs, "pay", "83767")
    workbench.sign_in("asha")
    first = decide(workbench, mine, "pay", "83767")
    decide(workbench, mine, "query", replaces=first, **WHY)  # one claim, decided twice
    for claim_id, hours in ages.items():
        workbench.run(lambda conn, of=(hours, claim_id): conn.execute(
            "update claims set created_at = now() - make_interval(hours => %s) where id = %s", of,
        ))  # fmt: skip
    found = metrics(workbench)
    assert (found["mine"], found["mine_today"], found["decided"]) == (1, 1, 2)
    assert (found["late"], found["due_soon"]) == (1, 2)  # of four days, or 96 hours


def test_a_period_is_compared_with_the_one_before(workbench: Any) -> None:
    workbench.sign_in("nisha")
    earlier, now = [workbench.claim(f"CLM-T{n}") for n in (1, 2)], workbench.claim("CLM-T3")
    decide(workbench, earlier[0], "pay", "83767")
    decide(workbench, earlier[1], "pay", "90000", **WHY)
    decide(workbench, now, "pay", "83767")
    for claims, received, decided in ((earlier, 16, 10), ([now], 1, 0)):  # days ago
        workbench.run(lambda conn, of=(received, claims): conn.execute(
            "update claims set created_at = now() - make_interval(days => %s) where id = any(%s)",
            of,
        ))  # fmt: skip
        workbench.run(lambda conn, of=(decided, claims): conn.execute(
            "update decisions set decided_at = now() - make_interval(days => %s)"
            " where claim_id = any(%s)", of,
        ))  # fmt: skip
    week = metrics(workbench, days=7)
    before = week["before"]
    assert (week["decided"], before["decided"]) == (1, 2)
    assert (week["in_time"], before["in_time"]) == (1, 0)  # six days are more than four
    assert week["turnaround_s"] == pytest.approx(86_400, abs=60)
    assert before["turnaround_s"] == pytest.approx(6 * 86_400, abs=60)
    assert week["decided_by_kind"] == {"accepted": 1, "settled": 0, "overridden": 0}
    assert before["decided_by_kind"] == {"accepted": 1, "settled": 0, "overridden": 1}


def test_what_was_decided_is_added_up_in_rupees(workbench: Any) -> None:
    workbench.sign_in("nisha")
    paid, changed = workbench.claim("CLM-T1"), workbench.claim("CLM-T2", billed=100000)
    asked = workbench.claim("CLM-T3", Decision.QUERY, payable=5000, billed=20000)
    decide(workbench, paid, "pay", "83767")
    decide(workbench, asked, "query")
    first = decide(workbench, changed, "pay", "83767")
    decide(workbench, changed, "reject", replaces=first, **WHY)  # only this one stands
    assert metrics(workbench)["outcomes"] == [
        {"decision": "partial", "claims": 1, "billed": "139300", "payable": "83767.00"},
        {"decision": "query", "claims": 1, "billed": "20000", "payable": None},
        {"decision": "reject", "claims": 1, "billed": "100000", "payable": "0.00"},
        {"decision": None, "claims": 3, "billed": "259300", "payable": "83767.00"},
    ]


def test_each_flag_says_what_became_of_its_claims(workbench: Any) -> None:
    workbench.sign_in("nisha")
    flags = (FraudFlag.DUPLICATE_BILL, FraudFlag.TOTAL_MISMATCH)
    paid = workbench.claim("CLM-T1", Decision.QUERY, flags=flags)
    refused = workbench.claim("CLM-T2", Decision.QUERY, flags=flags[:1])
    workbench.claim("CLM-T3", Decision.QUERY, flags=flags[:1])  # nobody has decided it
    decide(workbench, paid, "pay", "83767", flags, **WHY)
    decide(workbench, refused, "reject", None, flags[:1], **WHY)
    found = metrics(workbench)
    assert (found["flagged"], found["drafted"]) == (3, 3)
    assert found["flags"] == [
        {"code": "duplicate_bill", "claims": 3, "rejected": 1, "paid": 1, "open": 1},
        {"code": "total_mismatch", "claims": 1, "rejected": 0, "paid": 1, "open": 0},
    ]


def test_the_days_add_up_to_the_totals(workbench: Any) -> None:
    workbench.sign_in()
    for hours in (0, 30, 100, 160, 200):  # the last of them is over a week ago
        claim_id = workbench.claim(f"CLM-T{hours}")
        decide(workbench, claim_id, "pay", "83767")
        workbench.run(lambda conn, of=(hours, claim_id): conn.execute(
            "with moved as (update claims set created_at = created_at - make_interval(hours => %s)"
            " where id = %s returning id, created_at) update decisions"
            " set decided_at = moved.created_at from moved where claim_id = moved.id", of,
        ))  # fmt: skip
    week = metrics(workbench, days=7)
    assert len(week["daily"]) == 7
    for total in ("received", "decided"):
        assert week[total] == sum(day[total] for day in week["daily"])
    assert week["received"] in (3, 4)  # 160 hours are six days and a part of the seventh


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
    assert found["outcomes"] == [{"decision": None, "claims": 0, "billed": "0", "payable": None}]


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
