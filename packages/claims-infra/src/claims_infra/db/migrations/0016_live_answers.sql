-- The chat shows an answer while it is written (ADR-0021): what the copilot has done so far, which
-- stays with the answer, and the sentences that are proven already, until the whole answer is there.

alter table questions
    add column steps  jsonb not null default '[]',
    add column so_far jsonb not null default '[]';
