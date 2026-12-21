-- Phase 1: intake, pages, extraction, the job queue, model-call records and the audit log.
-- ARCHITECTURE.md section 11 describes every table. Money is numeric, never float.

create table claims (
    id              uuid primary key,
    external_id     text not null,            -- the claim id the sender uses (eval hook claim_id)
    policy_number   text not null,
    source          text not null check (source in ('upload', 'eval_hook', 'seed')),
    network         boolean,                  -- eval hook flag, read as network hospital (clause 1.2)
    idempotency_key text not null unique,     -- the same request twice is the same claim
    status          text not null default 'received' check (status in
                        ('received', 'processing', 'ready', 'in_review', 'decided', 'synced',
                         'sync_retrying', 'failed')),
    progress        smallint not null default 0 check (progress between 0 and 100),
    stage           text,                     -- the stage running or last finished
    facts           jsonb,                    -- resolved fields with candidates and reasons
    result          jsonb,                    -- the eval hook result payload, once ready
    error           text,                     -- why processing failed (no claim content)
    created_at      timestamptz not null default now(),
    updated_at      timestamptz not null default now()
);
create index claims_external on claims (external_id);

create table claim_files (
    id          uuid primary key,
    claim_id    uuid not null references claims (id) on delete cascade,
    position    integer not null,
    name        text not null,
    source_url  text,                         -- set for eval hook downloads
    sha256      text,                         -- set once the bytes are stored
    media_type  text,
    size_bytes  bigint,
    storage_key text,
    unique (claim_id, position)
);

create table pages (
    id            uuid primary key,
    claim_id      uuid not null references claims (id) on delete cascade,
    file_id       uuid not null references claim_files (id) on delete cascade,
    page_index    integer not null,
    page_key      text not null,              -- "<file name>#<page number>"
    image_key     text not null,              -- the rendered PNG in storage
    width         integer not null,
    height        integer not null,
    sha256        text not null,
    dhash         text not null,
    ocr           jsonb,                      -- words with boxes, confidences and line numbers
    ocr_engine    text,
    doc_type      text,
    classified_by text,                       -- rules or model
    read_by       text,                       -- ocr, model+ocr, model+ocr reread
    notes         text[] not null default '{}',
    duplicate_of  uuid references pages (id),
    unique (file_id, page_index),
    unique (claim_id, page_key)
);

create table extracted_fields (
    id          bigserial primary key,
    page_id     uuid not null references pages (id) on delete cascade,
    name        text not null,
    raw         text not null,
    value       text,
    method      text not null check (method in ('ocr', 'llm', 'llm+ocr')),
    confidence  real not null,
    box         integer[],                    -- x0, y0, x1, y1 on the page image
    alternative text,
    unique (page_id, name)
);

create table line_items (
    id          bigserial primary key,
    page_id     uuid not null references pages (id) on delete cascade,
    position    integer not null,
    description text not null,
    raw_amount  text not null,
    amount      numeric(14, 2),
    method      text not null check (method in ('ocr', 'llm', 'llm+ocr')),
    confidence  real not null,
    box         integer[],
    alternative text,
    unique (page_id, position)
);

create table jobs (
    id               bigserial primary key,
    kind             text not null,
    payload          jsonb not null,
    status           text not null default 'queued' check (status in ('queued', 'running', 'done', 'dead')),
    attempts         integer not null default 0,
    max_attempts     integer not null default 5,
    run_after        timestamptz not null default now(),
    lease_owner      text,
    lease_expires_at timestamptz,
    last_error       text,
    idempotency_key  text unique,
    created_at       timestamptz not null default now(),
    updated_at       timestamptz not null default now()
);
create index jobs_due on jobs (run_after, id) where status = 'queued';
create index jobs_leased on jobs (lease_expires_at) where status = 'running';

create table stage_runs (
    id          bigserial primary key,
    claim_id    uuid not null references claims (id) on delete cascade,
    stage       text not null,
    attempt     integer not null,
    started_at  timestamptz not null,
    duration_ms integer not null,
    detail      text not null default '',
    error       text
);
create index stage_runs_claim on stage_runs (claim_id);

create table llm_calls (
    id             bigserial primary key,
    claim_id       uuid references claims (id) on delete set null,
    task           text not null,
    model          text not null,
    region         text not null,
    prompt_version text not null,
    outcome        text not null,
    cost_usd       numeric(12, 6) not null,
    latency_ms     integer not null,
    detail         text not null default '',
    created_at     timestamptz not null default now()
);
create index llm_calls_claim on llm_calls (claim_id);

create table llm_replies (                    -- the record/replay cache: one row per request hash
    key        text primary key,
    reply      jsonb not null,
    created_at timestamptz not null default now()
);

create table audit_events (
    id         bigserial primary key,
    at         timestamptz not null default now(),
    actor      text not null,                 -- system:<component> or user:<id>
    claim_id   uuid references claims (id),
    event_type text not null,
    payload    jsonb not null,
    prev_hash  text,
    hash       text not null unique
);
create index audit_events_claim on audit_events (claim_id);

-- The audit log is append-only: no role, not even the application's, may change history.
create function audit_events_append_only() returns trigger language plpgsql as $$
begin
    raise exception 'audit_events is append-only';
end;
$$;
create trigger audit_events_no_update before update or delete on audit_events
    for each row execute function audit_events_append_only();
