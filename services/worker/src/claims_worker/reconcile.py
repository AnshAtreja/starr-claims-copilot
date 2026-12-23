"""Compares our decisions with what the insurer's core system holds.

    python -m claims_worker.reconcile [--days 7]        (`make reconcile`)

A decision the core does not have is queued to be sent again. Where the core holds something else,
the claim is listed for a person. Both are written to the audit log. Exit code: 0 when nothing
needs a person, 1 when a claim does, 2 when the core does not answer.
"""

import argparse
import asyncio
import sys
from collections import Counter

from claims_core.ports import DecisionLedger
from claims_core.reconcile import Comparison, Verdict, compare
from claims_infra.core_system.factory import connect_core
from claims_infra.db.audit import append_event
from claims_infra.db.decisions_repo import SYNC, SentDecision, send_again, sent_decisions
from claims_infra.db.migrate import migrate
from claims_infra.db.pool import Pool, open_pool
from claims_infra.errors import CoreError
from claims_infra.settings import Settings


async def reconcile(
    pool: Pool, core: DecisionLedger, *, days: int
) -> list[tuple[SentDecision, Comparison]]:
    """Every decision checked, with what was found. Raises CoreError when the core does not
    answer; what was checked before that is already repaired and in the audit log."""
    async with pool.connection() as conn:
        sent = await sent_decisions(conn, days=days)
    found: list[tuple[SentDecision, Comparison]] = []
    for decision in sent:
        held = await core.claim(decision.external_id)
        comparison = compare(decision.payable, decision.core_reference, held, decision.earlier)
        await _act(pool, decision, comparison)
        found.append((decision, comparison))
    return found


async def _act(pool: Pool, decision: SentDecision, comparison: Comparison) -> None:
    if comparison.verdict is Verdict.SAME:
        return
    async with pool.connection() as conn, conn.transaction():
        if comparison.verdict is Verdict.MISSING:
            await send_again(conn, decision.id, comparison.detail)
        await append_event(
            conn, actor=SYNC, event_type="core_drift", claim_id=decision.claim_id,
            payload={"decision_id": str(decision.id), "verdict": comparison.verdict.value,
                     "detail": comparison.detail},
        )  # fmt: skip


async def _run(settings: Settings, days: int) -> int:
    pool = await open_pool(settings.database_url, max_size=2)
    try:
        async with pool.connection() as conn:
            await migrate(conn)
        async with connect_core(settings) as core:
            try:
                found = await reconcile(pool, core, days=days)
            except CoreError as exc:
                print(f"stopped: {exc}", file=sys.stderr)
                return 2
    finally:
        await pool.close()
    counts = Counter(comparison.verdict for _, comparison in found)
    print(
        f"{len(found)} decisions of the last {days} days checked: {counts[Verdict.SAME]} the same,"
        f" {counts[Verdict.MISSING]} missing and sent again, {counts[Verdict.DIFFERENT]} different"
    )
    for decision, comparison in found:
        if comparison.verdict is not Verdict.SAME:
            print(f"  {decision.external_id}: {comparison.detail}")
    return 1 if counts[Verdict.DIFFERENT] else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=7, help="how far back to look (default 7)")
    args = parser.parse_args()
    return asyncio.run(_run(Settings(), args.days))


if __name__ == "__main__":
    sys.exit(main())
