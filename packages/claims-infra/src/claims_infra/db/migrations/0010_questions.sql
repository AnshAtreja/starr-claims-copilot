-- The officer's chat (ADR-0016): what was asked about a claim, and what was shown for it. Only this
-- table has the words: the audit log says who asked and what became of it, and no log has the text.

create table questions (
    id              uuid primary key,
    claim_id        uuid not null references claims (id) on delete cascade,
    asked_by        uuid not null references users (id),
    asked_at        timestamptz not null default now(),
    question        text not null,
    answered_at     timestamptz,              -- null: the worker has it
    answer          jsonb,                    -- as shown; null when no model gave one
    adjudication_id uuid references adjudications (id),  -- the working it was answered from
    model           text,                     -- provider:model
    prompt_version  text
);
create unique index questions_open on questions (claim_id) where answered_at is null;
create index questions_claim on questions (claim_id, asked_at);
create index questions_person on questions (asked_by, asked_at);
