-- The audit log is for what was decided or changed, and nothing ever leaves it (ADR-0023). Who signed
-- in and who looked at a claim is kept here instead: it may be deleted once nobody has to keep it.

create table access_log (
    id       bigserial primary key,
    at       timestamptz not null default now(),
    user_id  uuid not null references users (id),
    event    text not null check (event in ('signed_in', 'signed_out', 'claim_opened')),
    claim_id uuid references claims (id),
    constraint access_log_claim_check check ((event = 'claim_opened') = (claim_id is not null))
);
create index access_log_claim on access_log (claim_id, user_id, at);

-- A claim's history is read from its latest entry back, a few at a time.
drop index audit_events_claim;
create index audit_events_claim on audit_events (claim_id, id);
