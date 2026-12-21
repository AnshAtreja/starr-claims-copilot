"""Background worker: runs the claim pipeline stages and delivers decisions to the core system.

Jobs come from the Postgres queue (SELECT ... FOR UPDATE SKIP LOCKED). Every stage is
idempotent and checkpoints its output, so a retried job resumes where it stopped.
"""
