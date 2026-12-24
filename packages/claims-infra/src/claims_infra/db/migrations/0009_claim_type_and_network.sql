-- CR-001: what kind of claim it is, and whether its hospital is in the insurer's network. Nothing that
-- was there before changes, so the version of the app before this one still runs on this database.

alter table claims
    -- As the claim's result says; null until there is one. A result without a type was written by the
    -- version before, which knew one type only. It may still write some while this one starts.
    add column claim_type   text generated always as (
        case when result is not null then coalesce(result ->> 'claim_type', 'inpatient') end) stored,
    -- Who said what `network` holds: an officer, or what is known about the hospital. Null: whoever
    -- sent the claim.
    add column network_from text check (network_from in ('officer', 'hospital'));

-- What officers have said about hospitals, so that they are asked once about each.
create table hospitals (
    key     text primary key,                 -- claims_core.normalise.hospital_key of the name
    name    text not null,                    -- as the documents write it
    network boolean not null,
    set_by  text not null,                    -- user:<id>
    set_at  timestamptz not null default now()
);
