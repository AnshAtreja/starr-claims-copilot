"""Pages and what was read from them: the checkpoint the worker resumes from, and the data the
workbench shows (every value with its page, box, method and confidence)."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from claims_core.contract import DocType
from claims_core.ocr import OcrPage
from claims_core.readings import FieldReading, LineItem, Method, PageReading
from claims_infra.db.codec import (
    box_from_list,
    box_to_list,
    lines_from_json,
    lines_to_json,
    ocr_from_json,
    ocr_to_json,
)

type Conn = AsyncConnection[dict[str, Any]]


@dataclass(frozen=True)
class NewPage:
    file_id: UUID
    page_index: int
    page_key: str
    image_key: str
    width: int
    height: int
    sha256: str


@dataclass(frozen=True)
class StoredPage:
    id: UUID
    file_id: UUID
    page_index: int
    page_key: str
    image_key: str
    width: int
    height: int
    sha256: str
    ocr: OcrPage | None
    doc_type: DocType | None
    classified_by: str | None
    read_by: str | None
    notes: list[str]
    reading: PageReading | None


async def insert_pages(conn: Conn, claim_id: UUID, pages: list[NewPage]) -> dict[str, UUID]:
    """All pages of a claim in one transaction, so a crash never leaves half of them."""
    ids: dict[str, UUID] = {}
    async with conn.transaction():
        for page in pages:
            cursor = await conn.execute(
                "insert into pages (id, claim_id, file_id, page_index, page_key, image_key, width,"
                " height, sha256) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
                " on conflict (claim_id, page_key) do update set image_key = excluded.image_key"
                " returning id",
                (uuid4(), claim_id, page.file_id, page.page_index, page.page_key, page.image_key,
                 page.width, page.height, page.sha256),
            )  # fmt: skip
            row = await cursor.fetchone()
            assert row is not None
            ids[page.page_key] = UUID(str(row["id"]))
    return ids


async def save_ocr(conn: Conn, page_id: UUID, page: OcrPage) -> None:
    await conn.execute(
        "update pages set ocr = %s, ocr_engine = %s where id = %s",
        (Jsonb(ocr_to_json(page)), page.engine, page_id),
    )


async def save_class(
    conn: Conn, page_id: UUID, doc_type: DocType, *, classified_by: str, notes: list[str]
) -> None:
    await conn.execute(
        "update pages set doc_type = %s, classified_by = %s, notes = %s where id = %s",
        (doc_type.value, classified_by, notes, page_id),
    )


async def save_reading(
    conn: Conn, page_id: UUID, reading: PageReading, *, read_by: str, notes: list[str]
) -> None:
    async with conn.transaction():
        await conn.execute("delete from extracted_fields where page_id = %s", (page_id,))
        await conn.execute("delete from line_items where page_id = %s", (page_id,))
        for field in reading.fields.values():
            await conn.execute(
                "insert into extracted_fields (page_id, name, raw, value, method, confidence, box,"
                " alternative) values (%s, %s, %s, %s, %s, %s, %s, %s)",
                (page_id, field.name, field.raw, field.value, field.method.value, field.confidence,
                 box_to_list(field.box), field.alternative),
            )  # fmt: skip
        for position, item in enumerate(reading.line_items):
            await conn.execute(
                "insert into line_items (page_id, position, description, raw_amount, amount,"
                " method, confidence, box, alternative, written)"
                " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (page_id, position, item.description, item.raw_amount, item.amount,
                 item.method.value, item.confidence, box_to_list(item.box), item.alternative,
                 item.written),
            )  # fmt: skip
        lines = lines_to_json(reading.lines)
        await conn.execute(
            "update pages set read_by = %s, notes = %s, hindi_lines = %s where id = %s",
            (read_by, notes, Jsonb(lines) if lines else None, page_id),
        )


async def set_duplicates(conn: Conn, duplicates: dict[UUID, UUID]) -> None:
    for page_id, original in duplicates.items():
        await conn.execute("update pages set duplicate_of = %s where id = %s", (original, page_id))


async def load_pages(conn: Conn, claim_id: UUID) -> list[StoredPage]:
    cursor = await conn.execute(
        "select p.*, f.position from pages p join claim_files f on f.id = p.file_id"
        " where p.claim_id = %s order by f.position, p.page_index",
        (claim_id,),
    )
    rows = await cursor.fetchall()
    return [await _stored(conn, row) for row in rows]


async def _stored(conn: Conn, row: dict[str, Any]) -> StoredPage:
    doc_type = DocType(row["doc_type"]) if row["doc_type"] else None
    reading = None
    if row["read_by"] and doc_type is not None:
        reading = await _reading(conn, row, doc_type)
    return StoredPage(
        id=row["id"], file_id=row["file_id"], page_index=row["page_index"],
        page_key=row["page_key"], image_key=row["image_key"], width=row["width"],
        height=row["height"], sha256=row["sha256"],
        ocr=ocr_from_json(row["ocr"]) if row["ocr"] else None, doc_type=doc_type,
        classified_by=row["classified_by"], read_by=row["read_by"], notes=list(row["notes"]),
        reading=reading,
    )  # fmt: skip


async def _reading(conn: Conn, page: dict[str, Any], doc_type: DocType) -> PageReading:
    cursor = await conn.execute("select * from extracted_fields where page_id = %s", (page["id"],))
    fields = {
        r["name"]: FieldReading(r["name"], r["raw"], r["value"], Method(r["method"]),
                                r["confidence"], box_from_list(r["box"]), r["alternative"])
        for r in await cursor.fetchall()
    }  # fmt: skip
    cursor = await conn.execute(
        "select * from line_items where page_id = %s order by position", (page["id"],)
    )
    items = tuple(
        LineItem(r["description"], r["raw_amount"], Decimal(r["amount"]) if r["amount"] is not None
                 else None, Method(r["method"]), r["confidence"], box_from_list(r["box"]),
                 r["alternative"], r["written"])
        for r in await cursor.fetchall()
    )  # fmt: skip
    lines = lines_from_json(page["hindi_lines"])
    return PageReading(page["page_key"], doc_type, fields, items, lines)
