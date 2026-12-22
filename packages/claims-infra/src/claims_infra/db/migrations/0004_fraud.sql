-- Phase 3: fraud signals, and the register that finds the same bill in two claims.

create table bill_register (
    id            bigserial primary key,      -- the order in which bills were first presented
    claim_id      text not null,              -- the sender's claim id; pack claims have no claims row
    position      integer not null,           -- order among the claim's distinct bills
    hospital      text,
    bill_no       text,
    policy_number text,
    admission     date,
    discharge     date,
    total         numeric(14, 2),             -- the sum of the bill's lines
    created_at    timestamptz not null default now(),
    unique (claim_id, position)
);
create index bill_register_number on bill_register (bill_no);
create index bill_register_stay on bill_register (policy_number, admission, discharge);

create table fraud_signals (
    claim_id         uuid not null references claims (id) on delete cascade,
    position         integer not null,
    code             text not null,           -- as the eval hook reports it
    detector_version text not null,
    reason           text not null,           -- no names or dates of birth
    evidence         jsonb not null,          -- [{"label", "value", "page_id", "field"}]
    created_at       timestamptz not null default now(),
    primary key (claim_id, position)
);
