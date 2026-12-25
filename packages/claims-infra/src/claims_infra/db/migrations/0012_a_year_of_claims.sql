-- Decided claims are kept, so these tables only grow. Without an index the lists read every claim
-- or decision there ever was to show a few of them (ADR-0018).

create index decisions_of_claim on decisions (claim_id, decided_at);  -- a claim's last decision
create index decisions_when on decisions (decided_at);                -- the latest decisions
create index claims_received on claims (created_at);                  -- the claims of a month

-- With everything the work list searches and filters by, so that it need not open each claim.
drop index claims_queue;
create index claims_queue on claims (status, created_at)
    include (id, external_id, draft_decision);
