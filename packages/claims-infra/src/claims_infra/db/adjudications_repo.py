"""Saves adjudications (ARCHITECTURE section 7). The same claim, inputs and rule versions upsert
the same row, so a retried job never duplicates one; each new adjudication is audited once."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID, uuid4

from psycopg import AsyncConnection
from psycopg.types.json import Jsonb

from claims_core.adjudication import Adjudication, ClaimInput, LineResult
from claims_core.decision import Outcome
from claims_infra.db.adjudication_codec import citation_json, record_of, step_json
from claims_infra.db.audit import append_event

type Conn = AsyncConnection[dict[str, Any]]


async def save_adjudication(
    conn: Conn,
    claim_id: UUID,
    inputs: ClaimInput,
    adjudication: Adjudication,
    outcome: Outcome,
    page_ids: dict[str, UUID],
) -> UUID:
    """The adjudication's id; `page_ids` maps the pipeline's page keys to database page ids."""
    record = record_of(inputs, adjudication)
    async with conn.transaction():
        cursor = await conn.execute(
            "insert into adjudications (id, claim_id, inputs_sha256, ruleset_version,"
            " terms_version, member, answers, billed, payable, decision, decided_payable,"
            " reasons, clauses, steps, findings)"
            " values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " on conflict (claim_id, inputs_sha256, ruleset_version, terms_version) do nothing"
            " returning id",
            (uuid4(), claim_id, record.inputs_sha256, adjudication.ruleset_version,
             adjudication.terms_version, Jsonb(record.member), Jsonb(record.answers),
             adjudication.billed, adjudication.payable, outcome.decision.value, outcome.payable,
             list(outcome.reasons), list(outcome.clauses), Jsonb(record.steps),
             Jsonb(record.findings)),
        )  # fmt: skip
        row = await cursor.fetchone()
        if row is None:  # already saved by an earlier attempt: same inputs, same answer
            return await _existing(conn, claim_id, record.inputs_sha256, adjudication)
        adjudication_id = UUID(str(row["id"]))
        await _insert_lines(conn, adjudication_id, record.lines, page_ids)
        await append_event(
            conn, actor="system:worker", event_type="adjudicated",
            payload={"adjudication_id": str(adjudication_id),
                     "ruleset_version": adjudication.ruleset_version,
                     "terms_version": adjudication.terms_version,
                     "decision": outcome.decision.value, "payable": str(outcome.payable),
                     "clauses": list(outcome.clauses), "claim_type": outcome.claim_type.value,
                     "network": inputs.network},
            claim_id=claim_id,
        )  # fmt: skip
    return adjudication_id


async def _insert_lines(
    conn: Conn, adjudication_id: UUID, lines: Sequence[LineResult], page_ids: dict[str, UUID]
) -> None:
    rows = [
        (adjudication_id, n, page_ids.get(r.line.line.page_id), r.line.line.position,
         r.line.line.description, r.line.category.value if r.line.category else None,
         r.line.item, r.line.source, Jsonb(citation_json(r.line.citation)), r.line.note,
         r.line.line.amount, r.payable, Jsonb([step_json(step) for step in r.steps]))
        for n, r in enumerate(lines)
    ]  # fmt: skip
    async with conn.cursor() as cursor:
        await cursor.executemany(
            "insert into adjudication_lines (adjudication_id, position, page_id, line_position,"
            " description, category, item, category_source, citation, note, billed, payable,"
            " steps) values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            rows,
        )


async def _existing(
    conn: Conn, claim_id: UUID, inputs_sha256: str, adjudication: Adjudication
) -> UUID:
    cursor = await conn.execute(
        "select id from adjudications where claim_id = %s and inputs_sha256 = %s"
        " and ruleset_version = %s and terms_version = %s",
        (claim_id, inputs_sha256, adjudication.ruleset_version, adjudication.terms_version),
    )
    row = await cursor.fetchone()
    assert row is not None, "the conflicting row exists"
    return UUID(str(row["id"]))
