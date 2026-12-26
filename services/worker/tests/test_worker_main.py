import asyncio
import shutil
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from structlog.contextvars import get_contextvars

from claims_infra.download import DownloadError
from claims_infra.errors import (
    CoreRejectedError,
    CoreUnavailableError,
    DocumentError,
    FileProblem,
    LlmConfigError,
    ProviderError,
    ResidencyError,
)
from claims_infra.llm.gateway import LlmCall
from claims_infra.queue import Job
from claims_infra.settings import Settings
from claims_worker import jobs
from claims_worker.calls import ClaimCallSink, current_claim
from claims_worker.jobs import Failure, is_retryable, serve
from claims_worker.main import _deps, _gateway


@pytest.mark.parametrize(
    ("error", "retryable"),
    [
        (DocumentError("corrupt PDF", FileProblem.DAMAGED), False),
        (LlmConfigError("unknown model"), False),
        (ResidencyError("region not allowed"), False),
        (DownloadError("HTTP 404", retryable=False), False),
        (DownloadError("HTTP 503", retryable=True), True),
        (ProviderError("HTTP 429", retryable=True), True),
        (CoreRejectedError("INVALID_REQUEST"), False),
        (CoreUnavailableError("SYSTEM_BUSY"), True),
        (ConnectionResetError(), True),
    ],
)
def test_only_failures_that_can_pass_next_time_are_retried(
    error: Exception, retryable: bool
) -> None:
    assert is_retryable(error) is retryable


def test_model_calls_are_filed_under_the_claim_that_made_them() -> None:
    sink = ClaimCallSink()
    first, second = uuid4(), uuid4()

    def call(task: str) -> LlmCall:
        return LlmCall(task, "fake:model", "in", "v1", "ok", Decimal("0.001"), 10)

    async def work(claim_id: object, task: str) -> None:
        current_claim.set(claim_id)  # type: ignore[arg-type]
        await asyncio.sleep(0)
        sink.record(call(task))

    async def both() -> None:
        await asyncio.gather(work(first, "a"), work(second, "b"), work(first, "c"))

    asyncio.run(both())
    assert [c.task for c in sink.take(first)] == ["a", "c"]
    assert [c.task for c in sink.take(second)] == ["b"]
    assert sink.take(first) == []


class TwoJobs:
    """A queue that holds one job for each of two claims."""

    lease_s = 120

    def __init__(self) -> None:
        self.waiting = [Job(n, "test", {"claim_id": f"claim-{n}"}, 1, 5, "lease") for n in (1, 2)]

    async def lease(self) -> Job | None:
        return self.waiting.pop() if self.waiting else None

    async def complete(self, job: Job) -> None:
        return None


def test_log_lines_written_during_a_job_name_its_claim_and_no_other() -> None:
    named: dict[str, object] = {}

    async def work(job: Job) -> None:
        await asyncio.sleep(0.01)  # both jobs are now running
        named[job.payload["claim_id"]] = get_contextvars()["claim_id"]
        if len(named) == 2:
            stop.set()

    async def give_up(job: Job, failure: Failure) -> None:
        raise AssertionError(failure.error)

    async def scenario() -> None:
        await serve(TwoJobs(), work, give_up, at_once=2, poll_s=0.01, stop=stop)  # type: ignore[arg-type]

    stop = asyncio.Event()
    asyncio.run(scenario())
    assert named == {"claim-1": "claim-1", "claim-2": "claim-2"}


def test_a_job_that_hangs_is_cut_off_and_tried_again() -> None:
    failures: list[tuple[str, bool]] = []

    class OneJob(TwoJobs):
        async def fail(self, job: Job, error: str, *, retryable: bool) -> bool:
            failures.append((error, retryable))
            if len(failures) == 2:
                stop.set()
            return False

    async def hang(job: Job) -> None:
        await asyncio.Event().wait()

    async def give_up(job: Job, failure: Failure) -> None:
        raise AssertionError(failure.error)

    async def scenario() -> None:
        await serve(OneJob(), hang, give_up, at_once=1, poll_s=0.01, stop=stop, limit_s=0.02)  # type: ignore[arg-type]

    stop = asyncio.Event()
    asyncio.run(scenario())
    # both jobs were reached although the first one never came back
    assert failures == [("TimeoutError: cut off after 0.02 s", True)] * 2


def test_jobs_wait_in_the_queue_while_the_disk_is_nearly_full() -> None:
    queue, waiting = TwoJobs(), list[int]()

    def has_room() -> bool:
        waiting.append(len(queue.waiting))
        return len(waiting) > 3  # somebody has made room

    async def work(job: Job) -> None:
        stop.set()

    async def scenario() -> None:
        await serve(queue, work, None, at_once=1, poll_s=0.01, stop=stop, has_room=has_room)  # type: ignore[arg-type]

    stop = asyncio.Event()
    asyncio.run(asyncio.wait_for(scenario(), timeout=5))
    assert waiting[:4] == [2, 2, 2, 2]
    assert len(queue.waiting) < 2


def test_a_process_that_answers_shows_it_and_one_that_cannot_reach_its_queue_does_not_stay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alive = tmp_path / "alive"
    monkeypatch.setattr(jobs, "ALIVE", alive)

    class NoDatabase(TwoJobs):
        async def lease(self) -> Job | None:
            raise ConnectionResetError

    async def work(job: Job) -> None:
        if alive.exists():  # also while it is busy with a claim
            stop.set()

    async def scenario(queue: TwoJobs) -> None:
        await serve(queue, work, None, at_once=1, poll_s=0.01, stop=stop)  # type: ignore[arg-type]

    stop = asyncio.Event()
    asyncio.run(asyncio.wait_for(scenario(TwoJobs()), timeout=5))  # and it ends when told to
    stop.clear()
    with pytest.raises(ExceptionGroup):
        asyncio.run(asyncio.wait_for(scenario(NoDatabase()), timeout=5))


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract is not installed")
def test_with_the_models_switched_off_the_worker_needs_no_key() -> None:
    def deps(**settings: bool) -> object:
        chosen = Settings(_env_file=None, gemini_api_key=None, **settings)  # type: ignore[arg-type]
        gateway = _gateway(chosen, None, ClaimCallSink())  # type: ignore[arg-type]
        return _deps(chosen, None, None, gateway, None)  # type: ignore[arg-type]

    assert deps(extract_with_model=False).reader is None  # type: ignore[attr-defined]
    with pytest.raises(LlmConfigError):
        deps(extract_with_model=True)
