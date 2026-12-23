-- 0001 refuses to change or delete an audit row. TRUNCATE empties a table without touching its rows
-- one by one, so it needs a trigger of its own.
create trigger audit_events_no_truncate before truncate on audit_events
    for each statement execute function audit_events_append_only();
