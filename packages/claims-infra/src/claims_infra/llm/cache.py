"""Record/replay cache: an identical call is never paid for twice, and evals replay recordings."""

import hashlib
import json
from typing import Protocol

from pydantic import BaseModel

from claims_infra.llm.types import LlmRequest, ModelRef, Reply, TextPart


class ReplyCache(Protocol):
    async def get(self, key: str) -> Reply | None: ...

    async def put(self, key: str, reply: Reply) -> None: ...


class InMemoryReplyCache:
    """For tests and local runs; the Postgres-backed cache (Phase 1) has the same interface."""

    def __init__(self) -> None:
        self._replies: dict[str, Reply] = {}

    async def get(self, key: str) -> Reply | None:
        return self._replies.get(key)

    async def put(self, key: str, reply: Reply) -> None:
        self._replies[key] = reply


def cache_key(ref: ModelRef, request: LlmRequest, output_type: type[BaseModel]) -> str:
    """SHA-256 of everything that can change the answer: model, prompt, schema and content."""
    header = {
        "model": str(ref),
        "task": request.task.value,
        "prompt_version": request.prompt_version,
        "instructions": request.instructions,
        "schema": output_type.model_json_schema(),
        "effort": request.effort.value,
        "max_output_tokens": request.max_output_tokens,
    }
    digest = hashlib.sha256(json.dumps(header, sort_keys=True).encode())
    for part in request.parts:
        if isinstance(part, TextPart):
            digest.update(b"T" + hashlib.sha256(part.text.encode()).digest())
        else:
            payload = part.media_type.encode() + b"\x00" + part.data
            digest.update(b"I" + hashlib.sha256(payload).digest())
    return digest.hexdigest()
