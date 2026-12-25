# ADR-0002: Postgres is the system of record and the job queue

- Status: accepted
- Date: 2026-12-21

## Context
Claims processing is asynchronous: the eval hook and uploads must return immediately, while OCR,
model calls (seconds each) and the core system (2-6 s, expiring sessions) run in the background
with retries and progress. Volume is ~40,000 claims a month, about 2,000 per working day.

## Decision
Use a `jobs` table in Postgres. Workers claim jobs with `SELECT ... FOR UPDATE SKIP LOCKED`, hold
a lease with an expiry, retry with exponential backoff and full jitter, and dead-letter after a
maximum number of attempts. Jobs are enqueued in the same transaction as the state change that
causes them. Pushes to the core use a transactional outbox on the same principle.

## Consequences
- No lost or phantom jobs: a claim row and its job commit or roll back together.
- One stateful system to operate, back up and secure, which matters on-prem.
- Queue state is plain SQL, easy to inspect from the workbench and in incidents.
- Throughput is far above need (Postgres handles thousands of `SKIP LOCKED` claims a second);
  if volume grew by orders of magnitude we would move the queue, not the data.

## Alternatives considered
- **Redis + RQ/Arq/Celery:** a second stateful system and dual writes (state in Postgres, job in
  Redis) that can disagree after a crash.
- **Kafka / SQS:** built for far larger streams; SQS also adds cloud lock-in that conflicts with
  the on-prem install.

## Implementation notes (22 Dec)

- Built in `claims_infra/queue.py`. Leases last 2 minutes; the worker extends its lease with a
  heartbeat every third of that while a claim runs, so a slow claim is never handed to a second
  worker, and a crashed worker's job returns to the queue within 2 minutes.
- Every lease carries a random token (a fencing token). Complete, fail and extend match on it,
  so a worker whose lease expired and was taken over cannot overwrite the new holder's result.
- The outbox is the `jobs` table itself (Phase 4): a decision and its `push_decision` job are written
  in one transaction. A separate table would have needed the same leases, retries and dead letter
  (ADR-0010). Each worker process leases only its own kinds of job.
- Failures that cannot pass on a retry (a corrupt file, an invalid LLM configuration, a residency
  breach, an HTTP 404) are dead-lettered at once; others retry up to five times.
- Since 26 Dec a try counts even if its worker died and could not report it. Before, a job that took
  its worker down came back for ever (ADR-0018).
