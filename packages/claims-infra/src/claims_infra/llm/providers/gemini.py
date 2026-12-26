"""Gemini API adapter (a Google AI Studio key), through Google's Gen AI SDK.

The neutral request becomes one `generate_content` call: the instructions are the system
instruction, the parts are one user turn (page images inline), and the output is constrained to
the schema with `response_json_schema`. Effort maps to Gemini's thinking level. Usage is
normalised the way Google bills it: thinking tokens are output, and the prompt count already
includes cached tokens. SDK and network failures become `ProviderError`; an answer cut short or
blocked comes back with its stop reason, so the gateway can bill it and move on.
"""

from collections.abc import Mapping, Sequence
from typing import Any

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from claims_infra.errors import LlmConfigError, ProviderError
from claims_infra.llm.types import (
    Effort,
    ImagePart,
    LlmRequest,
    Part,
    Reply,
    ReplyListener,
    StopReason,
    Usage,
)

# The SDK's own transient codes: timeout, rate limit, server errors, overload.
_RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504, 529})

# Thinking levels every routed Gemini model accepts (Flash rejects "minimal").
_THINKING = {
    Effort.LOW: types.ThinkingLevel.LOW,
    Effort.MEDIUM: types.ThinkingLevel.MEDIUM,
    Effort.HIGH: types.ThinkingLevel.HIGH,
}

_REFUSED = frozenset(
    {
        types.FinishReason.SAFETY,
        types.FinishReason.RECITATION,
        types.FinishReason.LANGUAGE,
        types.FinishReason.BLOCKLIST,
        types.FinishReason.PROHIBITED_CONTENT,
        types.FinishReason.SPII,
        types.FinishReason.IMAGE_SAFETY,
        types.FinishReason.IMAGE_PROHIBITED_CONTENT,
        types.FinishReason.MODEL_ARMOR,
    }
)

# The JSON Schema keywords Gemini documents for `response_json_schema`, minus the `$` ones: refs
# are inlined below, because Gemini forbids other keywords next to a `$ref`.
_SCHEMA_KEYWORDS = frozenset(
    {
        "type",
        "format",
        "title",
        "description",
        "enum",
        "items",
        "prefixItems",
        "minItems",
        "maxItems",
        "minimum",
        "maximum",
        "anyOf",
        "oneOf",
        "properties",
        "additionalProperties",
        "required",
        "propertyOrdering",
    }
)


def build_gemini_client(
    api_key: str,
    *,
    timeout_s: float,
    attempts: int = 2,
    http_client: httpx2.AsyncClient | None = None,
) -> genai.Client:
    """A Gemini API client: a per-request timeout and one quick retry on transient errors.

    `vertexai=False` is explicit so that an environment variable cannot switch the endpoint, and
    with it the processing region, to Vertex AI. `http_client` lets tests answer without network.
    """
    options = types.HttpOptions(
        timeout=round(timeout_s * 1000),  # the SDK takes milliseconds
        retry_options=types.HttpRetryOptions(attempts=attempts, initial_delay=1.0, max_delay=8.0),
        httpx_async_client=http_client,
    )
    return genai.Client(vertexai=False, api_key=api_key, http_options=options)


class GeminiProvider:
    def __init__(self, client: genai.Client, *, region: str) -> None:
        self._client = client
        self._region = region

    @property
    def name(self) -> str:
        return "gemini"

    @property
    def region(self) -> str:
        return self._region

    async def generate(
        self,
        model: str,
        request: LlmRequest,
        output_type: type[BaseModel],
        listener: ReplyListener | None = None,
    ) -> Reply:
        config = types.GenerateContentConfig(
            system_instruction=request.instructions,
            max_output_tokens=request.max_output_tokens,
            response_mime_type="application/json",
            response_json_schema=gemini_schema(output_type),
            thinking_config=types.ThinkingConfig(thinking_level=_THINKING[request.effort]),
        )
        contents = types.Content(role="user", parts=[_part(part) for part in request.parts])
        try:
            if listener:
                return await self._written(model, contents, config, listener)
            response = await self._client.aio.models.generate_content(
                model=model, contents=contents, config=config
            )
        except errors.APIError as exc:
            raise ProviderError(_describe(exc), retryable=exc.code in _RETRYABLE_STATUS) from exc
        except errors.UnknownApiResponseError as exc:
            raise ProviderError("the response was not JSON", retryable=True) from exc
        except httpx2.TransportError as exc:  # timeouts, connection and protocol errors
            raise ProviderError(f"network: {type(exc).__name__}", retryable=True) from exc
        return _reply([response])

    async def _written(
        self,
        model: str,
        contents: types.Content,
        config: types.GenerateContentConfig,
        listener: ReplyListener,
    ) -> Reply:
        """The same call, with the reply in pieces as the model writes it."""
        pieces: list[types.GenerateContentResponse] = []
        async for piece in await self._client.aio.models.generate_content_stream(
            model=model, contents=contents, config=config
        ):
            pieces.append(piece)
            if piece.text:
                await listener(_text(pieces))
        if not any(_finish(piece) or piece.prompt_feedback for piece in pieces):
            raise ProviderError("the answer broke off", retryable=True)
        return _reply(pieces)

    async def list_models(self) -> frozenset[str]:
        try:
            pager = await self._client.aio.models.list()
            names = [model.name async for model in pager if model.name]
        except errors.APIError as exc:
            raise ProviderError(_describe(exc), retryable=exc.code in _RETRYABLE_STATUS) from exc
        except httpx2.TransportError as exc:
            raise ProviderError(f"network: {type(exc).__name__}", retryable=True) from exc
        return frozenset(name.removeprefix("models/") for name in names)


def _part(part: Part) -> types.Part:
    if isinstance(part, ImagePart):
        return types.Part.from_bytes(data=part.data, mime_type=part.media_type)
    return types.Part.from_text(text=part.text)


def _describe(exc: errors.APIError) -> str:
    """Status and Google's error text, cut short. That text names fields, not claim content."""
    status = f" {exc.status}" if exc.status else ""
    message = " ".join((exc.message or "").split())[:160]
    return f"HTTP {exc.code}{status}: {message}"


def _reply(pieces: Sequence[types.GenerateContentResponse]) -> Reply:
    """From the one response of a plain call, or from all the pieces of a streamed one."""
    counted = [piece.usage_metadata for piece in pieces if piece.usage_metadata]
    usage = _usage(counted[-1] if counted else None)  # each piece counts all before it as well
    if not any(piece.candidates for piece in pieces):  # the prompt was blocked, or nothing came
        blocked = any(p.prompt_feedback and p.prompt_feedback.block_reason for p in pieces)
        return Reply(json_text="", usage=usage, stop="refused" if blocked else "other")
    stop = _stop(next(filter(None, map(_finish, reversed(pieces))), None))
    return Reply(json_text=_text(pieces) if stop == "end" else "", usage=usage, stop=stop)


def _text(pieces: Sequence[types.GenerateContentResponse]) -> str:
    return "".join(piece.text or "" for piece in pieces)


def _finish(piece: types.GenerateContentResponse) -> types.FinishReason | None:
    return piece.candidates[0].finish_reason if piece.candidates else None


def _stop(reason: types.FinishReason | None) -> StopReason:
    if reason in (None, types.FinishReason.STOP, types.FinishReason.FINISH_REASON_UNSPECIFIED):
        return "end"
    if reason is types.FinishReason.MAX_TOKENS:
        return "max_tokens"
    return "refused" if reason in _REFUSED else "other"


def _usage(metadata: types.GenerateContentResponseUsageMetadata | None) -> Usage:
    if metadata is None:
        return Usage(input_tokens=0, output_tokens=0)
    return Usage(
        input_tokens=metadata.prompt_token_count or 0,
        output_tokens=(metadata.candidates_token_count or 0) + (metadata.thoughts_token_count or 0),
        cached_input_tokens=metadata.cached_content_token_count or 0,
    )


def gemini_schema(output_type: type[BaseModel]) -> dict[str, Any]:
    """The model's JSON Schema in the subset Gemini supports.

    References are inlined (keeping the descriptions beside them), a single-value `const` becomes
    an `enum`, and keywords Gemini does not support (defaults, patterns, ...) are dropped. The
    reply is still validated against the full pydantic model, so nothing is lost by sending less.
    """
    schema = output_type.model_json_schema()
    definitions = schema.pop("$defs", {})
    cleaned = _clean(schema, definitions, seen=())
    if not isinstance(cleaned, dict):
        raise LlmConfigError(f"{output_type.__name__}: the schema is not an object")
    return cleaned


def _clean(node: Any, definitions: Mapping[str, Any], seen: tuple[str, ...]) -> Any:
    if isinstance(node, list):
        return [_clean(item, definitions, seen) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        name = str(node["$ref"]).removeprefix("#/$defs/")
        if name in seen:
            raise LlmConfigError(f"recursive schema {name!r}: Gemini cannot take it inline")
        siblings = {key: value for key, value in node.items() if key != "$ref"}
        return _clean({**definitions[name], **siblings}, definitions, (*seen, name))
    cleaned: dict[str, Any] = {}
    for key, value in node.items():
        if key == "properties":
            cleaned[key] = {field: _clean(sub, definitions, seen) for field, sub in value.items()}
        elif key == "const":
            cleaned["enum"] = [value]
        elif key in _SCHEMA_KEYWORDS:
            cleaned[key] = _clean(value, definitions, seen)
    return cleaned
