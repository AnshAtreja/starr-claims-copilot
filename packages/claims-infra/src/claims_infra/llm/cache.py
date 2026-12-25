"""Record/replay cache: an identical call is never paid for twice, and evals replay recordings."""

import asyncio
import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from claims_infra.llm.types import LlmRequest, ModelRef, Reply, TextPart, Usage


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


class FileReplyCache:
    """Recorded replies as JSON files on local disk: evals replay them for free and identically.

    A reply repeats what the model read, so those about real papers belong where git ignores them.
    """

    def __init__(self, root: Path) -> None:
        self._root = root

    def _path(self, key: str) -> Path:
        return self._root / key[:2] / f"{key}.json"

    async def get(self, key: str) -> Reply | None:
        return await asyncio.to_thread(self._read, key)

    async def put(self, key: str, reply: Reply) -> None:
        await asyncio.to_thread(self._write, key, reply)

    def _read(self, key: str) -> Reply | None:
        path = self._path(key)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return Reply(
            json_text=data["json_text"],
            usage=Usage(**data["usage"]),
            latency_ms=data["latency_ms"],
            stop=data["stop"],
        )

    def _write(self, key: str, reply: Reply) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "json_text": reply.json_text,
            "usage": asdict(reply.usage),
            "latency_ms": reply.latency_ms,
            "stop": reply.stop,
        }
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload), encoding="utf-8")
        temporary.replace(path)  # atomic: a crash never leaves half a recording
