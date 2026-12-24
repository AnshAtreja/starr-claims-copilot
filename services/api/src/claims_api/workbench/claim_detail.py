"""One claim as the workbench shows it: every value with the place it was read from."""

from decimal import Decimal
from typing import Any
from uuid import UUID

from claims_api.workbench.claim_dto import (
    Adjudication,
    Box,
    ClaimDetail,
    ClaimField,
    ClauseAnswer,
    DeductionView,
    DraftView,
    Evidence,
    FieldCandidate,
    Finding,
    FlagRaised,
    Line,
    Member,
    Page,
    RecordedDecision,
    Source,
    Step,
)
from claims_core import adjudication as core
from claims_core.deductions import deductions
from claims_core.merge import NEEDS_A_LOOK_BELOW
from claims_core.policy import RuleBook
from claims_infra.db.claim_view import ClaimRecord, Row


class Places:
    """Where each printed field and bill line is."""

    def __init__(self, record: ClaimRecord) -> None:
        self._fields = {(row["page_id"], row["name"]): row["box"] for row in record.fields}
        self._lines = {(row["page_id"], row["position"]): row["box"] for row in record.items}

    def field(self, page_id: str | None, name: str | None) -> Source | None:
        if page_id is None:
            return None
        page = UUID(page_id)
        return Source(page_id=page, box=_box(self._fields.get((page, name))))

    def line(self, page_id: UUID | None, position: int) -> Source | None:
        if page_id is None:
            return None
        return Source(page_id=page_id, box=_box(self._lines.get((page_id, position))))


def _box(corners: list[int] | None) -> Box | None:
    if corners is None:
        return None
    x0, y0, x1, y1 = corners
    return Box(x0=x0, y0=y0, x1=x1, y1=y1)


def claim_detail(record: ClaimRecord, rulebook: RuleBook) -> ClaimDetail:
    claim, places = record.claim, Places(record)
    fields: dict[str, Any] = (claim["facts"] or {}).get("fields", {})
    return ClaimDetail(
        **{name: claim[name] for name in (
            "id", "external_id", "policy_number", "claim_type", "network", "network_from",
            "status", "progress", "stage", "error", "reviewer", "review_started_at",
        )},
        received_at=claim["created_at"],
        pages=[_page(row) for row in record.pages],
        fields=[_field(name, value, places) for name, value in fields.items()],
        flags=[_flag(row, places) for row in record.signals],
        draft=_draft(claim),
        adjudication=_adjudication(record, places, rulebook),
        decision=_decision(record.decision, claim["id"]),
    )  # fmt: skip


def _page(row: Row) -> Page:
    return Page(**row, number=row["page_index"] + 1, copy_of=row["duplicate_of"])


def _field(name: str, value: dict[str, Any], places: Places) -> ClaimField:
    candidates = [
        FieldCandidate(value=c["value"], doc_type=c["doc_type"], confidence=c["confidence"],
                       source=source)
        for c in value["candidates"]
        if (source := places.field(c["page_id"], c.get("source"))) is not None
    ]  # fmt: skip
    found, confidence = value["value"] is not None, value["confidence"]
    return ClaimField(
        name=name, value=value["value"], confidence=confidence, reason=value["reason"],
        needs_a_look=found and confidence < NEEDS_A_LOOK_BELOW,
        source=places.field(value["page_id"], value.get("source")), candidates=candidates,
    )  # fmt: skip


def _flag(row: Row, places: Places) -> FlagRaised:
    evidence = [
        Evidence(label=e["label"], value=e["value"], source=places.field(e["page_id"], e["field"]))
        for e in row["evidence"]
    ]
    return FlagRaised(code=row["code"], reason=row["reason"], evidence=evidence)


def _draft(claim: Row) -> DraftView | None:
    if claim["draft_decision"] is None:
        return None
    return DraftView(decision=claim["draft_decision"], payable=claim["draft_payable"],
                     reasons=claim["draft_reasons"])  # fmt: skip


def _adjudication(record: ClaimRecord, places: Places, rulebook: RuleBook) -> Adjudication | None:
    row = record.adjudication
    if row is None:
        return None
    ruleset = rulebook.version(row["ruleset_version"])
    taken_off = deductions([_steps(line["steps"]) for line in record.lines], _steps(row["steps"]))
    return Adjudication(
        id=row["id"],
        ruleset_version=row["ruleset_version"],
        wording=ruleset.wording.title if ruleset else "",
        member=Member(**row["member"]),
        billed=row["billed"],
        payable=row["payable"],
        deductions=[DeductionView.model_validate(d) for d in taken_off],
        lines=[
            Line(**line, source=places.line(line["page_id"], line["line_position"]))
            for line in record.lines
        ],
        steps=[Step(**step) for step in row["steps"]],
        findings=[Finding(**finding) for finding in row["findings"]],
        answers=[ClauseAnswer(**answer) for answer in row["answers"]],
        clauses=dict(ruleset.clauses) if ruleset else {},
    )


def _steps(stored: list[dict[str, Any]]) -> list[core.Step]:
    return [
        core.Step(
            s["rule_id"], s["clause_id"], s["note"], Decimal(s["before"]), Decimal(s["after"])
        )
        for s in stored
    ]


def _decision(row: Row | None, claim_id: UUID) -> RecordedDecision | None:
    return RecordedDecision(**row, on_another_copy=row["claim_id"] != claim_id) if row else None
