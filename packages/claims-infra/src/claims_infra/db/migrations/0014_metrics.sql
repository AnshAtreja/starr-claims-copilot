-- Without these the metrics of a month read every model call, every adjudication and every job there
-- ever was (ADR-0018).

create index llm_calls_when on llm_calls using brin (created_at);  -- rows are written in this order
create unique index adjudications_billed on adjudications (id) include (billed);
create index jobs_dead on jobs (kind) where status = 'dead';  -- the decisions the core never took
