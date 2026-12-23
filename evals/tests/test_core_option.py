"""make eval ARGS="--core": what it says about the core system's record of each claim's policy."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

from claims_core.member import Found, NoRecord, PolicyRecord, policy_problems, resolve_member
from claims_core.resolve import ClaimFacts
from claims_evals.run import core_differences
from claims_worker.context import ClaimRun

CARD = {"patient_name": "Asha Bhide", "plan": "smart", "sum_insured": "500000"}
RECORD = PolicyRecord(
    "SH-12345", "smart", "Asha Bhide", 46, "F", date(1980, 5, 1), Decimal(500000), date(2021, 4, 1)
)


def looked_up(found: Found) -> ClaimRun:
    member = resolve_member(CARD, found, plan_for=lambda plan: plan, admission=date(2026, 11, 2))
    facts = ClaimFacts({}, (), problems=policy_problems(found, CARD["patient_name"]))
    return ClaimRun("CLM-T1", [], "SH-12345", facts=facts, member=member)


def test_a_record_that_agrees_with_the_documents_says_nothing() -> None:
    assert core_differences(looked_up(RECORD)) == ()


def test_differences_are_named_without_their_values() -> None:
    other = replace(RECORD, sum_insured=Decimal(100000), member_name="Kishor Bhosale")
    said = "; ".join(core_differences(looked_up(other)))
    assert "another sum insured" in said
    assert "not the patient" in said
    assert not any(value in said for value in ("Kishor", "Asha", "100000", "500000"))


def test_a_policy_the_core_does_not_know_is_said_once() -> None:
    (said,) = core_differences(looked_up(NoRecord.UNKNOWN_POLICY))
    assert "has no policy with this number" in said
