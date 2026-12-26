"""How the pilot is doing, against the targets of docs/discovery/rollout-plan.md.

A period is a number of days in India up to today, so what is counted adds up to the days shown. The
numbers a target is set for are worked out for the period before as well.

Turnaround runs from the moment a claim is received to its first decision, so a decision that is
changed later does not count twice. Times are medians: one claim left open over a weekend should
not hide what a normal one takes.
"""

from dataclasses import asdict, dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, LiteralString
from uuid import UUID

from psycopg import AsyncConnection

from claims_core.contract import Decision, FraudFlag
from claims_core.review import Kind
from claims_infra.db.queue_view import SENT_AGAIN

type Conn = AsyncConnection[dict[str, Any]]

_BOUNDS = """
select (today + 1 - 2 * %(days)s)::timestamp at time zone 'Asia/Kolkata' as began,
       (today + 1 - %(days)s)::timestamp at time zone 'Asia/Kolkata' as begins,
       (today + 1)::timestamp at time zone 'Asia/Kolkata' as ends
  from (select (now() at time zone 'Asia/Kolkata')::date as today) in_india
"""
_DECIDED = """
with first as (
    select d.kind, d.actor, d.decided_at,
           extract(epoch from d.decided_at - c.created_at) as turnaround
      from decisions d join claims c on c.id = d.claim_id
     where d.decided_at >= %(begins)s and d.decided_at < %(ends)s
       and not exists (select 1 from decisions earlier where earlier.claim_id = d.claim_id
                          and (earlier.decided_at, earlier.id) < (d.decided_at, d.id)))
select count(*) as decided,
       count(*) filter (where actor = %(actor)s) as mine,
       count(*) filter (where turnaround <= %(target_days)s * 86400) as in_time,
       percentile_cont(0.5) within group (order by turnaround) as turnaround_s,
       count(*) filter (where kind = 'accepted') as accepted,
       count(*) filter (where kind = 'settled') as settled,
       count(*) filter (where kind = 'overridden') as overridden
  from first
"""
_COST = """
select round(coalesce(sum(cost_usd), 0) * %(usd_inr_rate)s / nullif(
           (select count(*) from claims where draft_decision is not null
               and created_at >= %(begins)s and created_at < %(ends)s), 0), 2) as cost_per_claim_inr
  from llm_calls
 where created_at >= %(begins)s and created_at < %(ends)s and claim_id is not null
   and outcome <> 'cache_hit'  -- its row carries the first call's price, but nothing was paid
"""
_WAITING = """
select count(*) as waiting, min(created_at) as oldest,
       count(*) filter (where created_at < now() - make_interval(days => %(target_days)s)) as late,
       count(*) filter (where created_at >= now() - make_interval(days => %(target_days)s)
           and created_at < now() - make_interval(days => %(target_days)s - 1)) as due_soon
  from claims where status in ('ready', 'in_review')
"""
_MINE_TODAY = """
select count(distinct claim_id) as mine_today from decisions
 where actor = %(actor)s and decided_at >= %(ends)s - interval '1 day' and decided_at < %(ends)s
"""
_FAILED: LiteralString = f"""
select count(*) as failed from claims c where c.status = 'failed' and not {SENT_AGAIN}
"""
_UNDELIVERED = """
select d.claim_id as id, d.external_id, count(*) over () as undelivered
  from jobs j join decisions d on d.id = (j.payload ->> 'decision_id')::uuid
 where j.kind = 'push_decision' and j.status = 'dead'
   and d.core_reference is null and not d.superseded
 order by d.decided_at limit 3
"""
_RECEIVED = """
select count(*) as received,
       count(*) filter (where draft_decision is not null and status <> 'deleted') as drafted,
       count(*) filter (where draft_decision = 'query' and status <> 'deleted') as queries,
       count(*) filter (where status <> 'deleted' and exists (
           select 1 from fraud_signals s where s.claim_id = c.id)) as flagged
  from claims c where created_at >= %(begins)s and created_at < %(ends)s
"""
_OUTCOMES = """
select d.decision, count(*) as claims,
       coalesce(sum(coalesce(a.billed, (  -- without a policy there is no adjudication
           select (facts #>> '{fields,total_billed,value}')::numeric
             from claims where id = d.claim_id))), 0) as billed,
       sum(d.payable) filter (where d.decision <> 'query') as payable
  from decisions d left join adjudications a on a.id = d.adjudication_id
 where not d.superseded and d.decided_at >= %(begins)s and d.decided_at < %(ends)s
 group by rollup (d.decision) order by d.decision
"""
_FLAGS = """
select code, count(*) as claims, count(*) filter (where decision = 'reject') as rejected,
       count(*) filter (where decision in ('approve', 'partial')) as paid,
       count(*) filter (where coalesce(decision, 'query') = 'query') as open
  from (select distinct s.code, s.claim_id, d.decision
          from claims c join fraud_signals s on s.claim_id = c.id
          left join lateral (select decision from decisions where claim_id = c.id
                              order by decided_at desc, id desc limit 1) d on true
         where c.created_at >= %(begins)s and c.created_at < %(ends)s
           and c.status <> 'deleted') per_claim
 group by code order by count(*) desc, code
"""
_REASONS = """
select reason_code, count(*) as decisions from decisions
 where reason_code is not null and decided_at >= %(begins)s and decided_at < %(ends)s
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
class Period:
    """What the pilot is judged by."""

    decided: int
    mine: int  # of these, decided by whoever asks
    in_time: int  # of these, decided within the turnaround target
    decided_by_kind: dict[Kind, int]
    turnaround_s: float | None  # median
    cost_per_claim_inr: Decimal | None  # what was paid for the models, for each claim they drafted


@dataclass(frozen=True)
class ClaimRef:
    id: UUID
    external_id: str


@dataclass(frozen=True)
class Outcome:
    """The decisions that stand."""

    decision: Decision | None  # None for all of them together, which come last
    claims: int
    billed: Decimal
    payable: Decimal | None  # None for a query, on which nothing is paid


@dataclass(frozen=True)
class FlagCount:
    """What became of the claims with a flag."""

    code: FraudFlag
    claims: int
    rejected: int
    paid: int
    open: int  # not decided yet, or sent back with a query


@dataclass(frozen=True)
class Day:
    day: date  # in India
    received: int
    decided: int


@dataclass(frozen=True)
class Metrics(Period):
    before: Period
    mine_today: int  # claims that whoever asks has decided since midnight in India
    waiting: int  # now, as are the next six
    oldest: datetime | None  # when the claim that has waited longest was received
    late: int  # claims waiting longer than the turnaround target
    due_soon: int  # claims that will be, within a day
    failed: int  # claims that could not be read
    undelivered: int  # decisions that the core never took and that are not sent again by themselves
    undelivered_claims: list[ClaimRef]  # the first few of them
    received: int
    drafted: int
    queries: int  # drafts that need a person's answer
    flagged: int
    outcomes: list[Outcome]
    flags: list[FlagCount]
    reasons: dict[str, int]  # why decisions departed from the draft
    daily: list[Day]


async def measure(
    conn: Conn, *, actor: str, days: int, target_days: int, usd_inr_rate: Decimal
) -> Metrics:
    """`actor` is whoever asks: their own decisions are counted, too."""
    params: dict[str, Any] = {
        "actor": actor, "days": days, "target_days": target_days, "usd_inr_rate": usd_inr_rate,
    }  # fmt: skip

    async def every(query: LiteralString) -> list[dict[str, Any]]:
        return await (await conn.execute(query, params)).fetchall()

    async def one(query: LiteralString) -> dict[str, Any]:
        (row,) = await every(query)  # each of these aggregates to one row
        return row

    async def period() -> Period:
        decided = await one(_DECIDED)
        by_kind = {kind: decided.pop(kind.value) for kind in Kind}
        return Period(**decided, decided_by_kind=by_kind, **await one(_COST))

    bounds = await one(_BOUNDS)
    params |= {"begins": bounds["began"], "ends": bounds["begins"]}
    before = await period()
    params |= {"begins": bounds["begins"], "ends": bounds["ends"]}
    undelivered = await every(_UNDELIVERED)
    return Metrics(
        **asdict(await period()),
        before=before,
        **await one(_MINE_TODAY),
        **await one(_WAITING),
        **await one(_FAILED),
        undelivered=undelivered[0]["undelivered"] if undelivered else 0,
        undelivered_claims=[ClaimRef(row["id"], row["external_id"]) for row in undelivered],
        **await one(_RECEIVED),
        outcomes=[Outcome(**row) for row in await every(_OUTCOMES)],
        flags=[FlagCount(**row) for row in await every(_FLAGS)],
        reasons={row["reason_code"]: row["decisions"] for row in await every(_REASONS)},
        daily=[Day(**row) for row in await every(_DAILY)],
    )
