"""One claim as the workbench shows it: every value with the place it was read from."""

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
    PageLine,
    RecordedDecision,
    Source,
    Step,
)
from claims_core.deductions import deductions
from claims_core.hindi.script import is_hindi
from claims_core.merge import NEEDS_A_LOOK_BELOW
from claims_core.policy import RuleBook
from claims_core.unanswered import NO_ANSWER, NO_ANSWER_FROM_CORE
from claims_infra.db.adjudication_codec import steps_from
from claims_infra.db.claim_view import ClaimRecord, Row


class AsRead:
    """Each printed field and bill line as it was read: where it is, and its words in Hindi."""

    def __init__(self, record: ClaimRecord) -> None:
        self._fields = {(row["page_id"], row["name"]): row for row in record.fields}
        self._lines = {(row["page_id"], row["position"]): row for row in record.items}

    def field(self, page_id: str | None, name: str | None) -> Source | None:
        if page_id is None:
            return None
        page = UUID(page_id)
        return Source(page_id=page, box=_box(self._fields.get((page, name), {}).get("box")))

    def hindi(self, page_id: str | None, name: str | None) -> str | None:
        raw = self._fields.get((UUID(page_id), name), {}).get("raw") if page_id else None
        return raw if raw and is_hindi(raw) else None

    def line(self, page_id: UUID | None, position: int) -> dict[str, Any]:
        row = self._lines.get((page_id, position), {})
        return {
            "source": Source(page_id=page_id, box=_box(row.get("box"))) if page_id else None,
            "written": row.get("written"),
            "needs_a_look": row.get("confidence", 1) < NEEDS_A_LOOK_BELOW,
        }


def _box(corners: list[int] | None) -> Box | None:
    if corners is None:
        return None
    x0, y0, x1, y1 = corners
    return Box(x0=x0, y0=y0, x1=x1, y1=y1)


def claim_detail(record: ClaimRecord, rulebook: RuleBook) -> ClaimDetail:
    claim, read = record.claim, AsRead(record)
    fields: dict[str, Any] = (claim["facts"] or {}).get("fields", {})
    return ClaimDetail(
        **{name: claim[name] for name in (
            "id", "external_id", "policy_number", "claim_type", "network", "network_from",
            "status", "progress", "stage", "bad_file", "reviewer", "review_started_at",
        )},
        unanswered=unanswered(record),
        received_at=claim["created_at"],
        pages=[_page(row) for row in record.pages],
        fields=[_field(name, value, read) for name, value in fields.items()],
        flags=[_flag(row, read) for row in record.signals],
        draft=_draft(claim),
        adjudication=_adjudication(record, read, rulebook),
        decision=_decision(record.decision, claim["id"]),
    )  # fmt: skip


def unanswered(record: ClaimRecord) -> bool:
    """Whether the AI service or the core system did not answer when this claim needed it."""
    notes = [note for page in record.pages for note in page["notes"]]
    notes += [line["note"] for line in record.lines]
    if record.adjudication is not None:
        notes += [answer["note"] for answer in record.adjudication["answers"]]
        notes += record.adjudication["member"]["notes"]
    return any(said in note for note in notes for said in (NO_ANSWER, NO_ANSWER_FROM_CORE))


def _page(row: Row) -> Page:
    lines = [
        PageLine(written=line["written"], english=line["english"],
                 source=Source(page_id=row["id"], box=_box(line["box"])))
        for line in row["hindi_lines"] or ()
    ]  # fmt: skip
    return Page(**row, number=row["page_index"] + 1, copy_of=row["duplicate_of"], lines=lines)


def _field(name: str, value: dict[str, Any], read: AsRead) -> ClaimField:
    candidates = [
        FieldCandidate(value=c["value"], doc_type=c["doc_type"], confidence=c["confidence"],
                       source=source)
        for c in value["candidates"]
        if (source := read.field(c["page_id"], c.get("source"))) is not None
    ]  # fmt: skip
    found, confidence = value["value"] is not None, value["confidence"]
    place = value["page_id"], value.get("source")
    return ClaimField(
        name=name, value=value["value"], confidence=confidence, reason=value["reason"],
        needs_a_look=found and confidence < NEEDS_A_LOOK_BELOW,
        written=read.hindi(*place) if found else None,
        source=read.field(*place), candidates=candidates,
    )  # fmt: skip


def _flag(row: Row, read: AsRead) -> FlagRaised:
    evidence = [
        Evidence(label=e["label"], value=e["value"], source=read.field(e["page_id"], e["field"]))
        for e in row["evidence"]
    ]
    return FlagRaised(code=row["code"], reason=row["reason"], evidence=evidence)


def _draft(claim: Row) -> DraftView | None:
    if claim["draft_decision"] is None:
        return None
    return DraftView(decision=claim["draft_decision"], payable=claim["draft_payable"],
                     reasons=claim["draft_reasons"])  # fmt: skip


def _adjudication(record: ClaimRecord, read: AsRead, rulebook: RuleBook) -> Adjudication | None:
    row = record.adjudication
    if row is None:
        return None
    ruleset = rulebook.version(row["ruleset_version"])
    by_line = [steps_from(line["steps"]) for line in record.lines]
    taken_off = deductions(by_line, steps_from(row["steps"]))
    return Adjudication(
        id=row["id"],
        ruleset_version=row["ruleset_version"],
        wording=ruleset.wording.title if ruleset else "",
        member=Member(**row["member"]),
        billed=row["billed"],
        payable=row["payable"],
        deductions=[DeductionView.model_validate(d) for d in taken_off],
        lines=[
            Line(**line, **read.line(line["page_id"], line["line_position"]))
            for line in record.lines
        ],
        steps=[Step(**step) for step in row["steps"]],
        findings=[Finding(**finding) for finding in row["findings"]],
        answers=[ClauseAnswer(**answer) for answer in row["answers"]],
        clauses=dict(ruleset.clauses) if ruleset else {},
    )


def _decision(row: Row | None, claim_id: UUID) -> RecordedDecision | None:
    return RecordedDecision(**row, on_another_copy=row["claim_id"] != claim_id) if row else None
