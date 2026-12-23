-- Phase 5: the workbench. Who signs in, the draft an officer works from, who has a claim open, and
-- how each decision compares with its draft.

create table users (
    id            uuid primary key,
    username      text not null unique check (username = lower(username)),
    name          text not null,              -- as colleagues see it
    role          text not null check (role in ('officer', 'supervisor')),
    password_hash text not null,
    created_at    timestamptz not null default now()
);

create table sessions (
    token_sha256 text primary key,            -- the browser has the token; a copy of this has not
    user_id      uuid not null references users (id) on delete cascade,
    expires_at   timestamptz not null
);

alter table claims
    -- the draft: always set once the claim is ready
    add column draft_decision    text check (draft_decision in
                                     ('approve', 'partial', 'reject', 'query')),
    add column draft_payable     numeric(14, 2),
    add column draft_reasons     text[] not null default '{}',
    add column adjudication_id   uuid references adjudications (id),  -- none: no ruleset applied
    add column reviewer_id       uuid references users (id),  -- who opened it while it was waiting
    add column review_started_at timestamptz;
create index claims_queue on claims (status, created_at);

update claims set draft_decision = result ->> 'decision',
                  draft_payable = (result ->> 'payable_amount')::numeric
 where result is not null;
update claims c set adjudication_id = a.id, draft_reasons = a.reasons
  from (select distinct on (claim_id) id, claim_id, reasons
          from adjudications order by claim_id, created_at desc) a
 where a.claim_id = c.id and c.result is not null;

alter table decisions
    add column kind        text not null check (kind in ('accepted', 'settled', 'overridden')),
    add column reason_code text;              -- what kind of reason, so causes can be counted
