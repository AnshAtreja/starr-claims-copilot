-- Phase 4: what a person decided about a claim, and whether the insurer's core system has it.
-- The message that delivers a decision is a push_decision job, written in the same transaction as
-- the decision (ADR-0010). The copilot's own draft decisions stay in adjudications.

create table decisions (
    id              uuid primary key,         -- also the RequestId the core knows it by
    claim_id        uuid not null references claims (id),
    external_id     text not null,            -- the claim id the core knows
    adjudication_id uuid references adjudications (id),  -- the draft it was made on, if any
    actor           text not null,            -- user:<id>
    decision        text not null check (decision in ('approve', 'partial', 'reject', 'query')),
    payable         numeric(14, 2) not null check (payable >= 0),
    reason          text not null,            -- sent to the core as Remarks
    superseded      boolean not null default false,  -- a later decision on the claim replaced it
    core_reference  text,                     -- null until the core has confirmed it
    core_status     text,
    decided_at      timestamptz not null default now(),
    delivered_at    timestamptz
);
create unique index decisions_current on decisions (external_id) where not superseded;
create index decisions_claim on decisions (external_id);
