"""Saves each stage's output to Postgres as the stage finishes, and rebuilds a claim from those
saves on a retry, so the pipeline resumes after the last completed stage."""

from collections.abc import Awaitable, Callable, Sequence
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

from claims_infra.db.adjudications_repo import save_adjudication
from claims_infra.db.claims_repo import ClaimRow, record_stage, set_status
from claims_infra.db.pages_repo import (
    NewPage,
    insert_pages,
    load_pages,
    save_class,
    save_ocr,
    save_reading,
    set_duplicates,
)
from claims_infra.db.signals_repo import save_signals
from claims_infra.documents.render import RenderedPage
from claims_infra.storage import LocalStorage
from claims_worker.context import ClaimFile, ClaimRun, Page, StageResult
from claims_worker.stages.hindi import DONE

type Conn = AsyncConnection[dict[str, Any]]

INDIA = ZoneInfo("Asia/Kolkata")
PROGRESS = {
    "normalise": 15, "ocr": 35, "classify": 45, "extract": 75, "hindi": 80, "resolve": 85,
    "member": 88, "fraud": 90, "adjudicate": 95,
}  # fmt: skip


class ClaimStore:
    def __init__(
        self,
        pool: AsyncConnectionPool[Any],
        storage: LocalStorage,
        claim_id: UUID,
        *,
        attempt: int,
        file_ids: dict[str, UUID],  # ClaimFile name -> claim_files.id
    ) -> None:
        self._pool, self._storage, self._claim_id = pool, storage, claim_id
        self._attempt, self._file_ids = attempt, file_ids
        self.page_ids: dict[str, UUID] = {}  # page key -> pages.id
        self.adjudication_id: UUID | None = None

    async def load(self, files: list[ClaimFile], claim: ClaimRow) -> ClaimRun:
        run = ClaimRun(
            claim.external_id, files, claim.policy_number,
            received_on=claim.received_at.astimezone(INDIA).date(),
        )  # fmt: skip
        if claim.network_from != "hospital":  # what is known about it may have been corrected since
            run.network, run.network_from = claim.network, claim.network_from
        names = {file_id: name for name, file_id in self._file_ids.items()}
        async with self._pool.connection() as conn:
            stored = await load_pages(conn, self._claim_id)
        for page in stored:
            png = await self._storage.get(page.image_key)
            rendered = RenderedPage(page.page_index, png, page.width, page.height, page.sha256)
            run.pages.append(
                Page(page.page_key, names[page.file_id], rendered, ocr=page.ocr,
                     doc_type=page.doc_type, classified_by=page.classified_by or "",
                     reading=page.reading, read_by=page.read_by or "", notes=list(page.notes))
            )  # fmt: skip
            self.page_ids[page.page_key] = page.id
        return run

    async def on_stage(self, run: ClaimRun, result: StageResult) -> None:
        async with self._pool.connection() as conn:
            await _SAVERS[result.stage](self, conn, run)
            await record_stage(
                conn, self._claim_id, stage=result.stage, attempt=self._attempt,
                duration_ms=run.stage_ms.get(result.stage, 0), detail=result.detail,
            )  # fmt: skip
            progress = PROGRESS.get(result.stage)
            await set_status(
                conn, self._claim_id, "processing", stage=result.stage, progress=progress
            )

    async def _save_pages(self, conn: Conn, run: ClaimRun) -> None:
        new: list[NewPage] = []
        for page in run.pages:
            if page.page_id in self.page_ids:
                continue
            image_key = await self._storage.put(page.rendered.png, prefix="pages", suffix=".png")
            r = page.rendered
            new.append(NewPage(self._file_ids[page.file_name], r.index, page.page_id, image_key,
                               r.width, r.height, r.sha256))  # fmt: skip
        self.page_ids |= await insert_pages(conn, self._claim_id, new)

    async def _save_ocr(self, conn: Conn, run: ClaimRun) -> None:
        for page in run.pages:
            if page.ocr is not None:
                await save_ocr(conn, self.page_ids[page.page_id], page.ocr)

    async def _save_classes(self, conn: Conn, run: ClaimRun) -> None:
        for page in run.pages:
            if page.doc_type is not None:
                await save_class(
                    conn, self.page_ids[page.page_id], page.doc_type,
                    classified_by=page.classified_by, notes=page.notes,
                )  # fmt: skip

    async def _save_readings(self, conn: Conn, run: ClaimRun) -> None:
        await self._save_pages_read(conn, run.pages)

    async def _save_hindi(self, conn: Conn, run: ClaimRun) -> None:
        """Only these pages were read again."""
        await self._save_pages_read(conn, [page for page in run.pages if DONE in page.read_by])

    async def _save_pages_read(self, conn: Conn, pages: Sequence[Page]) -> None:
        for page in pages:
            if page.reading is not None:
                await save_reading(
                    conn, self.page_ids[page.page_id], page.reading,
                    read_by=page.read_by, notes=page.notes,
                )  # fmt: skip

    async def _save_duplicates(self, conn: Conn, run: ClaimRun) -> None:
        if run.facts is not None:
            ids = self.page_ids
            await set_duplicates(conn, {ids[k]: ids[v] for k, v in run.facts.duplicates.items()})

    async def _save_nothing(self, conn: Conn, run: ClaimRun) -> None:
        """The member snapshot is saved with the adjudication it was used for."""

    async def _save_signals(self, conn: Conn, run: ClaimRun) -> None:
        await save_signals(conn, self._claim_id, run.signals, self.page_ids)

    async def _save_adjudication(self, conn: Conn, run: ClaimRun) -> None:
        if run.claim_input is None or run.adjudication is None or run.outcome is None:
            return  # no ruleset applied: the undecided outcome is saved with the claim
        self.adjudication_id = await save_adjudication(
            conn, self._claim_id, run.claim_input, run.adjudication, run.outcome, self.page_ids
        )


_SAVERS: dict[str, Callable[[ClaimStore, Conn, ClaimRun], Awaitable[None]]] = {
    "normalise": ClaimStore._save_pages,
    "ocr": ClaimStore._save_ocr,
    "classify": ClaimStore._save_classes,
    "extract": ClaimStore._save_readings,
    "hindi": ClaimStore._save_hindi,
    "resolve": ClaimStore._save_duplicates,
    "member": ClaimStore._save_nothing,
    "fraud": ClaimStore._save_signals,
    "adjudicate": ClaimStore._save_adjudication,
}
