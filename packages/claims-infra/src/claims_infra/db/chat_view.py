"""What the chat may answer from, for one claim (ADR-0016)."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

from claims_core.chat.sources import ClaimSources, gather
from claims_core.chat.working import DraftRecord, Fact, describe
from claims_core.checks import Problem, ProblemCode
from claims_core.contract import ClaimType, Decision, DocType
from claims_core.policy import RuleBook
from claims_infra.db.adjudication_codec import adjudication_from, member_from, signal_from
from claims_infra.db.claim_view import ClaimRecord, load_claim_record
from claims_infra.db.codec import ocr_from_json

type Conn = AsyncConnection[dict[str, Any]]

# A page that repeats another one is not counted in the claim, so it is not a source either.
_PAGES = """
select p.id, p.image_key, p.doc_type, p.ocr
  from pages p join claim_files f on f.id = p.file_id
 where p.claim_id = %s and p.duplicate_of is null
 order by f.position, p.page_index
"""


@dataclass(frozen=True)
class ChatMaterial:
    sources: ClaimSources
    pictures: dict[str, str]  # page id -> where its picture is in storage
    adjudication_id: UUID | None  # the working is of this calculation


async def load_material(conn: Conn, claim_id: UUID, rulebook: RuleBook) -> ChatMaterial | None:
    """None while the claim has no draft."""
    record = await load_claim_record(conn, claim_id)
    if record is None or record.claim["draft_decision"] is None:
        return None
    draft = draft_record(record, rulebook)
    pages = await (await conn.execute(_PAGES, (claim_id,))).fetchall()
    sources = gather(
        [(str(p["id"]), DocType(p["doc_type"]), ocr_from_json(p["ocr"])) for p in pages],
        draft.ruleset.clauses if draft.ruleset else {},
        describe(draft),
    )
    pictures = {str(page["id"]): page["image_key"] for page in pages}
    return ChatMaterial(sources, pictures, record.claim["adjudication_id"])


def draft_record(record: ClaimRecord, rulebook: RuleBook) -> DraftRecord:
    claim, worked_out = record.claim, record.adjudication
    return DraftRecord(
        Decision(claim["draft_decision"]),
        claim["draft_payable"],
        tuple(claim["draft_reasons"]),
        tuple(Fact(name, field["value"], field["reason"])
              for name, field in claim["facts"]["fields"].items()),
        tuple(Problem(ProblemCode(p["code"]), p["page_id"], p["detail"])
              for p in claim["facts"]["problems"]),
        tuple(signal_from(row) for row in record.signals),
        rulebook.version(worked_out["ruleset_version"]) if worked_out else None,
        member_from(worked_out["member"]) if worked_out else None,
        adjudication_from(worked_out, record.lines, ClaimType(claim["claim_type"]))
        if worked_out
        else None,
    )  # fmt: skip
