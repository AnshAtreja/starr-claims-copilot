-- Somebody who leaves keeps their row, because their decisions carry their name, but is locked out.
alter table users add column blocked_at timestamptz;  -- null: may sign in
