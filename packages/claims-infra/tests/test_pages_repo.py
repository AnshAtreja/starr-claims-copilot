"""Stored pages: a reading comes back as it was saved, also one of a page in Hindi."""

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from decimal import Decimal

import pytest

from claims_core.contract import DocType
from claims_core.ocr import Box
from claims_core.readings import FieldReading, LineItem, Method, PageReading, WrittenLine
from claims_infra.db.claims_repo import NewClaim, NewFile, create_claim, get_files
from claims_infra.db.pages_repo import (
    NewPage,
    insert_pages,
    load_pages,
    save_class,
    save_reading,
)
from claims_infra.db.pool import Pool

type PoolFactory = Callable[[], AbstractAsyncContextManager[Pool]]

HERE = Box(10, 20, 300, 60)
ENGLISH = PageReading(
    "bill.pdf#1", DocType.BILL,
    {"printed_total": FieldReading("printed_total", "4,500.00", "4500.00", Method.AGREED, 0.95,
                                   HERE)},
    (LineItem("Pharmacy", "4,500.00", Decimal(4_500), Method.LLM, 0.6, None, "4,800.00"),),
)  # fmt: skip
HINDI = PageReading(
    "bill.pdf#1", DocType.BILL,
    {"patient_name": FieldReading("patient_name", "सुनील जोशी", "Sunil Joshi", Method.MODELS, 0.8,
                                  HERE, "Sunil Doshi")},
    (LineItem("Medicines", "४,५००/-", Decimal(4_500), Method.MODELS, 0.8, HERE, None, "दवाइयाँ"),),
    (WrittenLine("दवाइयाँ ४,५००/-", "Medicines 4,500", HERE), WrittenLine("धन्यवाद", "Thank you")),
)  # fmt: skip


@pytest.mark.parametrize("reading", [ENGLISH, HINDI])
def test_a_reading_comes_back_as_it_was_saved(db: PoolFactory, reading: PageReading) -> None:
    async def scenario() -> PageReading | None:
        async with db() as pool, pool.connection() as conn:
            files = [NewFile("bill.pdf", source_url="https://files.test/1")]
            new = NewClaim("CLM-T1", "POL-T1", "seed", None, "pages-1", files)
            claim_id, _ = await create_claim(conn, new)
            (file,) = await get_files(conn, claim_id)
            page = NewPage(file.id, 0, "bill.pdf#1", "pages/1.png", 1_000, 1_400, "x")
            (page_id,) = (await insert_pages(conn, claim_id, [page])).values()
            await save_class(conn, page_id, DocType.BILL, classified_by="rules", notes=[])
            for _ in range(2):  # the second time is a retry
                await save_reading(conn, page_id, reading, read_by="model+ocr", notes=["n"])
            (stored,) = await load_pages(conn, claim_id)
            return stored.reading

    assert asyncio.run(scenario()) == reading
