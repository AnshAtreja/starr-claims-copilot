"""Provider-neutral types for the LLM gateway. Nothing here knows which vendor answers."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class LlmTask(StrEnum):
    """Every job a model does in the pipeline. Each task has its own route in settings."""

    CLASSIFY_PAGE = "classify_page"  # page type, only when the OCR keyword rules are unsure
    EXTRACT_PAGE = "extract_page"  # read one page into its document type's schema
    REREAD_PAGE = "reread_page"  # second reading of a page that failed a deterministic check
    READ_HINDI = "read_hindi"  # second reading of a page in Hindi, with its English (bonus)
    CATEGORISE_LINES = "categorise_lines"  # unfamiliar bill wording -> policy category
    INTERPRET_CLAUSE = "interpret_clause"  # clause reading with a quote that code verifies
    CHAT = "chat"  # an officer's questions about one claim (bonus)


class Effort(StrEnum):
    """How much hidden reasoning a model may spend. Reasoning is billed as output tokens."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class ModelRef:
    """One model at one provider, written `provider:model` in settings."""

    provider: str
    model: str

    def __str__(self) -> str:
        return f"{self.provider}:{self.model}"


@dataclass(frozen=True)
class TextPart:
    text: str


@dataclass(frozen=True)
class ImagePart:
    data: bytes
    media_type: str  # image/png or image/jpeg


type Part = TextPart | ImagePart


@dataclass(frozen=True)
class LlmRequest:
    """One model call, described without reference to any provider."""

    task: LlmTask
    prompt_version: str  # bumped on any prompt or schema change; stored with every value read
    instructions: str  # the rules for the model; claim content never goes here
    parts: tuple[Part, ...]  # claim content (page images, text), always treated as data
    max_output_tokens: int = 4096
    effort: Effort = Effort.LOW


@dataclass(frozen=True)
class Usage:
    """Billed tokens. `input_tokens` includes `cached_input_tokens`; adapters normalise to this."""

    input_tokens: int
    output_tokens: int  # includes reasoning tokens
    cached_input_tokens: int = 0


# Why the model stopped. Only "end" is a finished answer; the others are billed but never used:
# "max_tokens" ran out of output budget, "refused" is a safety or policy block, "other" is anything
# else the provider reports.
type StopReason = Literal["end", "max_tokens", "refused", "other"]


@dataclass(frozen=True)
class Reply:
    """A provider's answer: JSON text for the requested schema, its token usage and why it ended."""

    json_text: str
    usage: Usage
    latency_ms: int = 0  # set by the gateway and cached, so a replayed eval reports live latency
    stop: StopReason = "end"


# Hears a reply while it is written: the JSON so far, from its beginning. It is empty when a model
# begins, also when that is the next one on the route. Nobody has validated it: only the result is.
type ReplyListener = Callable[[str], Awaitable[None]]


@dataclass(frozen=True)
class LlmResult[T: BaseModel]:
    """A validated answer plus everything needed to explain and cost it."""

    output: T
    model: ModelRef
    region: str
    prompt_version: str
    usage: Usage
    cost_usd: Decimal
    latency_ms: int
    cache_hit: bool
