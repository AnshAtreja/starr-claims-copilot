-- A claim that should not be here, such as one uploaded twice, can be deleted. It leaves every list
-- but stays in the database with its papers and its audit trail, and can be brought back.

alter table claims add column deleted_from text;  -- the status it had; null: it is not deleted
alter table claims drop constraint claims_status_check;
alter table claims add constraint claims_status_check check (status in
    ('received', 'processing', 'ready', 'in_review', 'decided', 'synced', 'sync_retrying', 'failed',
     'deleted'));
alter table claims add constraint claims_deleted_from_check
    check ((status = 'deleted') = (deleted_from is not null));
