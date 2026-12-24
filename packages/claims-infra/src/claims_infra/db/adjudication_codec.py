"""An adjudication and the inputs it read, as the JSON and rows stored in Postgres.

The inputs hash covers everything the rules and the decision read except the ruleset and wording
table, which are identified by their versions; together they say exactly which rules priced which
facts. What only some rulesets read is in the hash of claims under those: a claim priced before a
rule existed keeps its hash.
"""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from claims_core.adjudication import (
    Adjudication,
    BillLine,
    ClaimInput,
    ClauseAnswer,
    Finding,
    FindingKind,
    LineResult,
    PricedLine,
    Step,
)
from claims_core.categories import LineCategory
from claims_core.contract import ClaimType, FraudFlag
from claims_core.member import Member
from claims_core.policy import Citation
from claims_core.signals import Evidence, Signal

type Row = dict[str, Any]


@dataclass(frozen=True)
class AdjudicationRecord:
    inputs_sha256: str
    member: dict[str, Any]
    answers: list[dict[str, Any]]
    steps: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    lines: list[LineResult]


def record_of(inputs: ClaimInput, adjudication: Adjudication) -> AdjudicationRecord:
    member = member_json(inputs.member)
    answers = [answer_json(answer) for answer in inputs.answers.values()]
    hashed: dict[str, Any] = {
        "member": member,
        "answers": answers,
        "stay": _fields(inputs.stay),
        "treatment": _fields(inputs.treatment),
        "lines": [priced_json(line) for line in inputs.lines],
        "problems": [_fields(problem) for problem in inputs.problems],
        "signals": [signal_json(signal) for signal in inputs.signals],
    }
    if inputs.ruleset.day_care is not None:
        hashed["says_day_care"] = inputs.says_day_care
    if inputs.ruleset.non_network_co_pay is not None:
        hashed["network"] = inputs.network
    digest = hashlib.sha256(json.dumps(hashed, sort_keys=True).encode()).hexdigest()
    return AdjudicationRecord(
        digest,
        member,
        answers,
        [step_json(step) for step in adjudication.steps],
        [finding_json(finding) for finding in adjudication.findings],
        list(adjudication.lines),
    )


def member_json(member: Member) -> dict[str, Any]:
    return _fields(member)


def answer_json(answer: ClauseAnswer) -> dict[str, Any]:
    data = _fields(answer)
    data["citation"] = citation_json(answer.citation)
    return data


def priced_json(priced: PricedLine) -> dict[str, Any]:
    line = priced.line
    return {
        "page": line.page_id,
        "position": line.position,
        "description": line.description,
        "amount": _plain(line.amount),
        "category": _plain(priced.category),
        "item": priced.item,
        "source": priced.source,
        "citation": citation_json(priced.citation),
    }


def signal_json(signal: Signal) -> dict[str, Any]:
    return {**_fields(signal), "evidence": [_fields(item) for item in signal.evidence]}


def step_json(step: Step) -> dict[str, Any]:
    return _fields(step)


def finding_json(finding: Finding) -> dict[str, Any]:
    return _fields(finding)


def citation_json(citation: Citation | None) -> dict[str, str] | None:
    return {"clause_id": citation.clause_id, "quote": citation.quote} if citation else None


def adjudication_from(row: Row, lines: Iterable[Row], claim_type: ClaimType) -> Adjudication:
    """The way back: a row of `adjudications` with its lines. The claim's own row has its type."""
    return Adjudication(
        row["ruleset_version"], row["terms_version"], tuple(_line_from(line) for line in lines),
        steps_from(row["steps"]), row["billed"], row["payable"],
        tuple(Finding(**{**f, "kind": FindingKind(f["kind"])}) for f in row["findings"]),
        claim_type,
    )  # fmt: skip


def _line_from(row: Row) -> LineResult:
    citation = Citation(**row["citation"]) if row["citation"] else None
    category = LineCategory(row["category"]) if row["category"] else None
    line = BillLine(str(row["page_id"]), row["line_position"], row["description"], row["billed"])
    priced = PricedLine(line, category, row["item"], row["category_source"], citation, row["note"])
    return LineResult(priced, row["payable"], steps_from(row["steps"]))


def steps_from(stored: Iterable[Row]) -> tuple[Step, ...]:
    return tuple(
        Step(**{**s, "before": Decimal(s["before"]), "after": Decimal(s["after"])}) for s in stored
    )


def member_from(stored: Row) -> Member:
    insured, start = stored["sum_insured"], stored["first_policy_start"]
    return Member(**{
        **stored,
        "sum_insured": Decimal(insured) if insured is not None else None,
        "first_policy_start": date.fromisoformat(start) if start else None,
        "notes": tuple(stored["notes"]),
    })  # fmt: skip


def signal_from(row: Row) -> Signal:
    evidence = tuple(Evidence(**item) for item in row["evidence"])
    return Signal(FraudFlag(row["code"]), row["version"], row["reason"], evidence)


def _fields(obj: object) -> dict[str, Any]:
    """A dataclass's fields, JSON-safe."""
    return {name: _plain(value) for name, value in vars(obj).items()}


def _plain(value: Any) -> Any:
    """JSON-safe: Decimal as a string (never a float), dates in ISO form, enums by value."""
    if isinstance(value, dict):
        return {str(_plain(k)): _plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_plain(v) for v in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    if hasattr(value, "value") and isinstance(value.value, str):  # StrEnum
        return value.value
    return value
