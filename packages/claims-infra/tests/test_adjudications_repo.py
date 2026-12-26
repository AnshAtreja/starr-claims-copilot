"""Stored adjudications: a retry upserts the same row and is audited once; a changed input or
ruleset version makes a new row beside the old one."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from claims_core.adjudication import BillLine, ClaimInput, Stay, Treatment
from claims_core.checks import Problem, ProblemCode
from claims_core.citations import price_by_table
from claims_core.contract import ClaimType, FraudFlag
from claims_core.decision import decide
from claims_core.engine import adjudicate
from claims_core.member import Member
from claims_core.signals import Evidence, Signal
from claims_infra.db.adjudication_codec import (
    adjudication_from,
    member_from,
    record_of,
    signal_from,
    signal_json,
)
from claims_infra.db.adjudications_repo import save_adjudication
from claims_infra.db.audit import claim_events
from claims_infra.db.claim_view import load_claim_record
from claims_infra.db.claims_repo import NewClaim, NewFile, create_claim, get_files, save_outcome
from claims_infra.db.pages_repo import NewPage, insert_pages
from claims_infra.db.pool import Pool
from claims_infra.rulesets import load_rulebook

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]

BOOK = load_rulebook(Path(__file__).resolve().parents[3] / "rulesets")


def claim_input(nursing: str = "4800.00", year: int = 2026) -> ClaimInput:
    ruleset = BOOK.ruleset("smart", date(year, 11, 21))
    assert ruleset is not None
    lines = [("Room rent", "108000.00"), ("Nursing charges", nursing), ("Gloves", "250.00")]
    priced = []
    for n, (description, amount) in enumerate(lines):
        placed = price_by_table(BillLine("bill.pdf#1", n, description, Decimal(amount)),
                                BOOK.terms, ruleset)  # fmt: skip
        assert placed is not None
        priced.append(placed)
    member = Member("smart", Decimal(1000000), 50, None, {"plan": "ID card"})
    stay = Stay(date(year, 11, 21), date(year, 11, 27), "Single room", Decimal(18000), 6)
    return ClaimInput(ruleset, BOOK.terms, member, stay,
                      Treatment("Dengue fever", "A90", None, None), tuple(priced))  # fmt: skip


def test_the_inputs_hash_follows_the_inputs_and_money_stays_exact() -> None:
    first = record_of(claim_input(), adjudicate(claim_input()))
    again = record_of(claim_input(), adjudicate(claim_input()))
    dearer = record_of(claim_input("4900.00"), adjudicate(claim_input("4900.00")))
    assert first.inputs_sha256 == again.inputs_sha256 != dearer.inputs_sha256
    # What the decision reads counts too: the same amounts with a fraud signal are a new decision
    signal = Signal(FraudFlag.DUPLICATE_BILL, "1", "Bill already presented with claim CLM-A", ())
    problem = Problem(ProblemCode.LINES_DIFFER_FROM_TOTAL, "bill.pdf#1", "x")
    for changed in (
        replace(claim_input(), signals=(signal,)), replace(claim_input(), problems=(problem,)),
    ):  # fmt: skip
        assert record_of(changed, adjudicate(changed)).inputs_sha256 != first.inputs_sha256
    assert first.member["sum_insured"] == "1000000"  # a string, never a float
    assert all(isinstance(step["after"], str) for step in first.steps)


def test_a_new_rule_leaves_the_hash_of_claims_under_older_rules_alone() -> None:
    def digest(inputs: ClaimInput) -> str:
        return record_of(inputs, adjudicate(inputs)).inputs_sha256

    older, newer = claim_input(), claim_input(year=2027)
    # What the code gave before CR-001: a 2026 claim worked out again is still the same adjudication
    assert digest(older) == "a814470d91db8fd8e98f15a3486e0744aa38a7149bac2e89e9b05f0f4e64f3af"
    for changed in ({"network": False}, {"says_day_care": True}):
        assert digest(replace(older, **changed)) == digest(older)
        assert digest(replace(newer, **changed)) != digest(newer)


def test_a_retry_saves_one_adjudication_and_audits_it_once(db: PoolFactory) -> None:
    inputs = claim_input()
    result = adjudicate(inputs)
    outcome = decide(result, inputs)

    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            files = [NewFile("bill.pdf", source_url="https://files.test/1")]
            claim_id, _ = await create_claim(
                conn, NewClaim("CLM-T1", "POL-T1", "seed", None, "adj-1", files)
            )
            first = await save_adjudication(conn, claim_id, inputs, result, outcome, {})
            again = await save_adjudication(conn, claim_id, inputs, result, outcome, {})
            assert again == first
            newer = replace(result, ruleset_version="smart-2027.1")
            other = await save_adjudication(conn, claim_id, inputs, newer, outcome, {})
            assert other != first  # a new ruleset version is kept beside the old one
            rows = await (await conn.execute(
                "select payable, decision from adjudications where id = %s", (first,)
            )).fetchall()  # fmt: skip
            # Rs 60,000 room (4.1) + Rs 2,667 nursing (4.2) + Rs 0 gloves (5.1)
            assert rows == [{"payable": Decimal("62667.00"), "decision": "partial"}]
            lines = await (await conn.execute(
                "select description, payable, steps from adjudication_lines"
                " where adjudication_id = %s order by position", (first,),
            )).fetchall()  # fmt: skip
            assert [(r["description"], r["payable"]) for r in lines] == [
                ("Room rent", Decimal("60000.00")),
                ("Nursing charges", Decimal("2667.00")),
                ("Gloves", Decimal("0.00")),
            ]
            assert [s["rule_id"] for s in lines[1]["steps"]] == [
                "ROOM_RENT_PROPORTIONATE", "ROUNDING",
            ]  # fmt: skip

    asyncio.run(scenario())


def test_a_stored_adjudication_comes_back_as_it_was(db: PoolFactory) -> None:
    """The chat explains amounts from the rows, so nothing may be lost or rounded on the way."""
    inputs = replace(claim_input(), member=replace(
        claim_input().member, first_policy_start=date(2024, 2, 1), notes=("a note",),
    ))  # fmt: skip
    result = adjudicate(inputs)
    outcome = decide(result, inputs)

    async def scenario() -> None:
        async with db() as pool, pool.connection() as conn:
            claim = NewClaim("CLM-T1", "POL-T1", "seed", None, "adj-2", [NewFile("bill.pdf")])
            claim_id, _ = await create_claim(conn, claim)
            (file,) = await get_files(conn, claim_id)
            page = NewPage(file.id, 0, "bill.pdf#1", "images/x", 10, 10, "x")
            pages = await insert_pages(conn, claim_id, [page])
            adjudication_id = await save_adjudication(
                conn, claim_id, inputs, result, outcome, pages
            )
            await save_outcome(
                conn, claim_id, facts={"fields": {}}, draft=outcome, network=(None, None),
                result={"decision": "partial", "payable_amount": 1, "fraud_flags": [],
                        "claim_type": "inpatient"},
                adjudication_id=adjudication_id,
            )  # fmt: skip
            assert (await claim_events(conn, claim_id))[0].payload == {
                "decision": "partial", "payable_amount": 1, "fraud_flags": [],
                "claim_type": "inpatient", "network": None,
                "adjudication_id": str(adjudication_id),
                "ruleset_version": result.ruleset_version, "terms_version": result.terms_version,
                "clauses": list(outcome.clauses),
            }  # fmt: skip
            record = await load_claim_record(conn, claim_id)
            assert record is not None
            assert record.adjudication is not None
            back = adjudication_from(record.adjudication, record.lines, ClaimType.INPATIENT)
            on_page = str(pages["bill.pdf#1"])
            lines = tuple(
                replace(r, line=replace(r.line, line=replace(r.line.line, page_id=on_page)))
                for r in result.lines
            )
            assert back == replace(result, lines=lines)
            assert member_from(record.adjudication["member"]) == inputs.member

    asyncio.run(scenario())


def test_a_stored_signal_comes_back_as_it_was() -> None:
    evidence = (Evidence("printed total", "INR 97,250", "page-1", "total"), Evidence("sum", "1"))
    signal = Signal(FraudFlag.TOTAL_MISMATCH, "1", "The total does not match", evidence)
    assert signal_from(signal_json(signal)) == signal
