-- Why a claim could not be read, for its officer: which file is to blame, and what is wrong with it.
-- `error` stays as it is, for operators.

alter table claims add column bad_file jsonb;  -- {"name", "problem"}; null: no file is to blame
