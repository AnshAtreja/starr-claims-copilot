-- Phase 2: adjudication. One row per distinct (claim, inputs, ruleset version, wording version):
-- re-running a claim upserts the same row; a new ruleset version adds a row beside the old one.

create table adjudications (
    id              uuid primary key,
    claim_id        uuid not null references claims (id) on delete cascade,
    inputs_sha256   text not null,            -- hash of everything the rules read, bar the ruleset
    ruleset_version text not null,            -- e.g. smart-2026.1
    terms_version   text not null,            -- e.g. wording-2026.1
    member          jsonb not null,           -- plan, sum insured, age, first start, sources
    answers         jsonb not null,           -- clause questions and how each was settled
    billed          numeric(14, 2) not null,
    payable         numeric(14, 2) not null,  -- after every rule, before the decision
    decision        text not null check (decision in ('approve', 'partial', 'reject', 'query')),
    decided_payable numeric(14, 2) not null,  -- 0 for a reject
    reasons         text[] not null,
    clauses         text[] not null,          -- clauses that changed the amount or decided it
    steps           jsonb not null,           -- claim-level steps: total, 4.3, 6.1, 1.3, rounding
    findings        jsonb not null,           -- rejects, officer items and notes
    created_at      timestamptz not null default now(),
    unique (claim_id, inputs_sha256, ruleset_version, terms_version)
);
create index adjudications_claim on adjudications (claim_id, created_at);

create table adjudication_lines (
    adjudication_id uuid not null references adjudications (id) on delete cascade,
    position        integer not null,         -- order across the claim's bills
    page_id         uuid references pages (id),
    line_position   integer not null,         -- order on its bill page (line_items.position)
    description     text not null,
    category        text,                     -- null: not placed, so an officer decides
    item            text,                     -- the clause 5.1 item, for non-payable lines
    category_source text not null,            -- wording table, model (verified), unresolved, ...
    citation        jsonb,                    -- {"clause_id": "4.2", "quote": "nursing charges"}
    note            text not null default '',
    billed          numeric(14, 2),           -- null: the amount could not be read
    payable         numeric(14, 2) not null,
    steps           jsonb not null,           -- [{rule_id, clause_id, note, before, after}]
    primary key (adjudication_id, position)
);
