"""Everything the workbench shows about one claim, read in one go."""

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from psycopg import AsyncConnection

type Conn = AsyncConnection[dict[str, Any]]
type Row = dict[str, Any]


@dataclass(frozen=True)
class ClaimRecord:
    claim: Row
    pages: list[Row]  # in the order received
    fields: list[Row]  # where each printed field is, and its words
    items: list[Row]  # where each bill line is, how sure it is, and its words if not English
    adjudication: Row | None  # none: no ruleset applied, or not there yet
    lines: list[Row]
    signals: list[Row]
    decision: Row | None  # the one that stands for the insurer's claim id


async def load_claim_record(conn: Conn, claim_id: UUID) -> ClaimRecord | None:
    claim = await _one(
        conn,
        "select c.*, r.name as reviewer from claims c left join users r on r.id = c.reviewer_id"
        " where c.id = %s",
        claim_id,
    )
    if claim is None:
        return None
    on_claim = "join pages p on p.id = x.page_id where p.claim_id = %s"
    return ClaimRecord(
        claim,
        await _all(
            conn,
            "select p.id, p.page_index, p.doc_type, p.width, p.height, p.duplicate_of, p.read_by,"
            " p.notes, p.hindi_lines, f.name as file"
            " from pages p join claim_files f on f.id = p.file_id"
            " where p.claim_id = %s order by f.position, p.page_index",
            claim_id,
        ),
        await _all(
            conn, f"select x.page_id, x.name, x.box, x.raw from extracted_fields x {on_claim}",
            claim_id,
        ),
        await _all(
            conn, "select x.page_id, x.position, x.box, x.written, x.confidence"
            f" from line_items x {on_claim}",
            claim_id,
        ),
        await _one(conn, "select * from adjudications where id = %s", claim["adjudication_id"]),
        await _all(
            conn,
            "select * from adjudication_lines where adjudication_id = %s order by position",
            claim["adjudication_id"],
        ),
        await _all(
            conn,
            "select code, detector_version as version, reason, evidence from fraud_signals"
            " where claim_id = %s order by position",
            claim_id,
        ),
        await _one(
            conn,
            "select d.*, u.name as decided_by, coalesce(j.status = 'dead', false) as given_up"
            " from decisions d left join users u on d.actor = 'user:' || u.id"
            " left join jobs j on j.idempotency_key = 'push:' || d.id"
            " where d.external_id = %s and not d.superseded",
            claim["external_id"],
        ),
    )  # fmt: skip


async def find_page_image(conn: Conn, claim_id: UUID, page_id: UUID) -> str | None:
    """The storage key of a page's image, if the page belongs to the claim."""
    cursor = await conn.execute(
        "select image_key from pages where id = %s and claim_id = %s", (page_id, claim_id)
    )
    row = await cursor.fetchone()
    return str(row["image_key"]) if row else None


async def _one(conn: Conn, query: str, value: object) -> Row | None:
    return await (await conn.execute(query, (value,))).fetchone()


async def _all(conn: Conn, query: str, value: object) -> list[Row]:
    return await (await conn.execute(query, (value,))).fetchall()
