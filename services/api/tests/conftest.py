"""The API on a real, empty database, with the demo accounts, and a way to put claims in it."""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from claims_api.main import create_app
from claims_api.workbench.demo_users import DEMO_USERS
from claims_core.contract import Decision, FraudFlag
from claims_core.decision import Outcome
from claims_core.signals import Evidence, Signal
from claims_infra.db.claims_repo import NewClaim, create_claim, save_outcome
from claims_infra.db.signals_repo import save_signals
from claims_infra.settings import Settings

PASSWORDS = {username: password for username, _, _, password in DEMO_USERS}


@dataclass
class Workbench:
    client: TestClient
    db: Any

    def sign_in(self, username: str = "asha") -> None:
        body = {"username": username, "password": PASSWORDS[username]}
        assert self.client.post("/api/session", json=body).status_code == 200

    def run[T](self, work: Callable[[Any], Awaitable[T]]) -> T:
        """`work` with a database connection of its own."""

        async def connected() -> T:
            async with self.db() as pool, pool.connection() as conn:
                return await work(conn)

        return asyncio.run(connected())

    def rows(self, query: str) -> list[dict[str, Any]]:
        async def fetch(conn: Any) -> list[dict[str, Any]]:
            return list(await (await conn.execute(query)).fetchall())

        return self.run(fetch)

    def claim(self, external_id: str = "CLM-T1", decision: Decision | None = Decision.PARTIAL,
              payable: int = 83767, billed: int = 139300,
              flags: tuple[FraudFlag, ...] = (), confidence: float = 0.9) -> UUID:  # fmt: skip
        """A claim with a draft, as the worker leaves it; without a decision, one just received."""

        async def add(conn: Any) -> UUID:
            new = NewClaim(external_id, "STH2409318", "seed", True, str(uuid4()), [])
            claim_id, _ = await create_claim(conn, new)
            if decision is None:
                return claim_id
            signals = [Signal(flag, "1", "Looks wrong", (Evidence("a", "b"),)) for flag in flags]
            await save_signals(conn, claim_id, signals, {})
            total = {"value": str(billed), "page_id": None, "confidence": confidence,
                     "reason": "sum", "candidates": []}  # fmt: skip
            await save_outcome(
                conn, claim_id, facts={"fields": {"total_billed": total}},
                result={"decision": decision.value, "payable_amount": payable, "fraud_flags": []},
                draft=Outcome(decision, Decimal(payable), ("Payable as per policy",), ()),
                adjudication_id=None, network=(True, None),
            )  # fmt: skip
            return claim_id

        return self.run(add)


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None, database_url=database_url, storage_local_root=str(tmp_path),
        public_base_url="https://claims.example", seed_demo_users=True, claim_max_files=3,
        claim_max_file_mb=1, extract_with_model=True, chat_questions_per_day=40,
    )  # fmt: skip


@pytest.fixture
def workbench(settings: Settings, db: Any) -> Iterator[Workbench]:
    # https, or the client would not send back a cookie that is marked secure
    with TestClient(create_app(settings), base_url="https://claims.example") as client:
        yield Workbench(client, db)
