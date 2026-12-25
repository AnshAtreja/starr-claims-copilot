"""Runs the claim stages in order, timing each one (the latency-per-step metric).

Every stage skips work whose output already exists, so running the pipeline again on a partly
processed claim resumes where it stopped. The worker persists the claim between stages; the eval
runner runs the same stages in memory.
"""

import time
from collections.abc import Awaitable, Callable, Sequence

from structlog.contextvars import bound_contextvars

from claims_worker.context import ClaimRun, Deps, StageContext, StageResult
from claims_worker.stages import (
    adjudicate,
    classify,
    extract,
    fraud,
    hindi,
    member,
    normalise,
    ocr,
    resolve,
)

type Stage = Callable[[StageContext], Awaitable[StageResult]]
type OnStage = Callable[[ClaimRun, StageResult], Awaitable[None]]

STAGES: tuple[tuple[str, Stage], ...] = (
    ("normalise", normalise.run),
    ("ocr", ocr.run),
    ("classify", classify.run),
    ("extract", extract.run),
    ("hindi", hindi.run),
    ("resolve", resolve.run),
    ("member", member.run),
    ("fraud", fraud.run),
    ("adjudicate", adjudicate.run),
)


async def run_pipeline(
    claim: ClaimRun,
    deps: Deps,
    *,
    stages: Sequence[tuple[str, Stage]] = STAGES,
    on_stage: OnStage | None = None,
) -> list[StageResult]:
    """`on_stage` runs after each stage: the worker uses it to checkpoint the claim."""
    ctx = StageContext(claim, deps)
    results: list[StageResult] = []
    for name, stage in stages:
        started = time.perf_counter()
        with bound_contextvars(stage=name):  # on every log line the stage writes
            result = await stage(ctx)
        claim.stage_ms[name] = round((time.perf_counter() - started) * 1000)
        results.append(result)
        if on_stage is not None:
            await on_stage(claim, result)
    return results
