"""How the pilot is doing, against the targets of docs/discovery/rollout-plan.md.

Turnaround runs from the moment a claim is received to its first decision, so a decision that is
changed later does not count twice. Times are medians: one claim left open over a weekend should
not hide what a normal one takes.
"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from psycopg import AsyncConnection

from claims_core.review import Kind

type Conn = AsyncConnection[dict[str, Any]]

_DECIDED = """
with first as (
    select d.kind, extract(epoch from d.decided_at - c.created_at) as turnaround,
           extract(epoch from d.decided_at - c.review_started_at) as handling
      from decisions d join claims c on c.id = d.claim_id
     where d.decided_at > now() - make_interval(days => %(days)s)
       and not exists (select 1 from decisions earlier where earlier.claim_id = d.claim_id
                          and (earlier.decided_at, earlier.id) < (d.decided_at, d.id)))
select count(*) as decided,
       percentile_cont(0.5) within group (order by turnaround) as turnaround,
       percentile_cont(0.9) within group (order by turnaround) as slowest,
       percentile_cont(0.5) within group (order by handling) as handling,
       count(*) filter (where kind = 'accepted') as accepted,
       count(*) filter (where kind = 'settled') as settled,
       count(*) filter (where kind = 'overridden') as overridden
  from first
"""
_RECEIVED = """
select count(*) as received,
       count(*) filter (where draft_decision is not null) as drafted,
       count(*) filter (where draft_decision = 'query') as queries,
       count(*) filter (where exists (select 1 from fraud_signals s where s.claim_id = c.id))
           as flagged
  from claims c where created_at > now() - make_interval(days => %(days)s)
"""
_WAITING = """
select count(*) as waiting, min(created_at) as oldest,
       count(*) filter (where created_at < now() - make_interval(days => %(target_days)s)) as late
  from claims where status in ('ready', 'in_review')
"""
_PROCESSING = """
select percentile_cont(0.5) within group (order by seconds) as processing
  from (select sum(s.duration_ms) / 1000.0 as seconds
          from stage_runs s join claims c on c.id = s.claim_id
         where c.created_at > now() - make_interval(days => %(days)s)
           and c.draft_decision is not null
         group by s.claim_id) per_claim
"""
_COST = """
select coalesce(sum(l.cost_usd), 0) as cost_usd
  from llm_calls l join claims c on c.id = l.claim_id
 where c.created_at > now() - make_interval(days => %(days)s)
   and l.outcome <> 'cache_hit'  -- its row carries the first call's price, but nothing was paid
"""
_REASONS = """
select reason_code, count(*) as decisions from decisions
 where reason_code is not null and decided_at > now() - make_interval(days => %(days)s)
 group by reason_code order by count(*) desc, reason_code
"""
_DAILY = """
with days as (
    select day, day::timestamp at time zone 'Asia/Kolkata' as begins,
           (day + 1)::timestamp at time zone 'Asia/Kolkata' as ends
      from (select (now() at time zone 'Asia/Kolkata')::date - back as day
              from generate_series(0, %(days)s::int - 1) back) in_india)
select day,
       (select count(*) from claims where created_at >= begins and created_at < ends) as received,
       (select count(distinct claim_id) from decisions
         where decided_at >= begins and decided_at < ends) as decided
  from days order by day
"""


@dataclass(frozen=True)
class Day:
    day: date  # in India
    received: int
    decided: int


@dataclass(frozen=True)
class Metrics:
    received: int
    drafted: int
    queries: int  # drafts that need a person's answer
    flagged: int
    waiting: int
    oldest: datetime | None  # when the claim that has waited longest was received
    late: int  # claims waiting longer than the turnaround target
    decided: int
    decided_by_kind: dict[Kind, int]
    turnaround_s: float | None  # median
    slowest_s: float | None  # nine in ten claims are decided faster than this
    handling_s: float | None  # median, from opening a claim to deciding it
    processing_s: float | None  # median, the copilot's own work on a claim
    cost_usd: Decimal  # what was paid for the model calls of the claims received
    reasons: dict[str, int] = field(default_factory=dict)  # why decisions departed from the draft
    daily: list[Day] = field(default_factory=list)


async def measure(conn: Conn, *, days: int, target_days: int) -> Metrics:
    params = {"days": days, "target_days": target_days}

    async def one(query: str) -> dict[str, Any]:
        row = await (await conn.execute(query, params)).fetchone()
        assert row is not None, "every query aggregates to one row"
        return row

    async def every(query: str) -> list[dict[str, Any]]:
        return await (await conn.execute(query, params)).fetchall()

    received, waiting, decided = await one(_RECEIVED), await one(_WAITING), await one(_DECIDED)
    return Metrics(
        **received,
        **waiting,
        decided=decided["decided"],
        decided_by_kind={kind: decided[kind.value] for kind in Kind},
        turnaround_s=decided["turnaround"],
        slowest_s=decided["slowest"],
        handling_s=decided["handling"],
        processing_s=(await one(_PROCESSING))["processing"],
        cost_usd=(await one(_COST))["cost_usd"],
        reasons={row["reason_code"]: row["decisions"] for row in await every(_REASONS)},
        daily=[Day(**row) for row in await every(_DAILY)],
    )
