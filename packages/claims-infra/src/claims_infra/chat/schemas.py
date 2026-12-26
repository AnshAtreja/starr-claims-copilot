"""What the chat's model must return: statements, each with the words it rests on, and the parts of
the question that they leave open.

The statements come first, so that the model has looked before it says what is missing and whether
the question is answered.
"""

from typing import Literal

from pydantic import BaseModel, Field
from pydantic_core import from_json


class Quote(BaseModel):
    source: str = Field(description="the label of the source, such as P2, W7 or 4.1")
    words: str = Field(description="words copied exactly from that source, a whole line of it")


class Statement(BaseModel):
    text: str = Field(description="one short plain sentence for the officer")
    quotes: list[Quote] = Field(description="what the sentence rests on: at least one")


class OpenPart(BaseModel):
    words: str = Field(description="that part of the officer's question, copied from it exactly")
    why: Literal["not_found", "declined"]


class ChatReply(BaseModel):
    statements: list[Statement] = Field(description="at most six; none if no source says it")
    leaves: list[OpenPart] = Field(
        description="each part of the question that no statement answers; none if all are answered"
    )
    verdict: Literal["answered", "partly", "not_found", "declined"] = Field(
        description="how far the statements answer the question"
    )


def finished_statements(reply: str) -> list[Statement]:
    """Those that the model has written to their end, from a reply that is still being written. The
    last one is finished when something comes after it."""
    try:
        so_far = from_json(reply, allow_partial="trailing-strings")
        written = so_far.get("statements") if isinstance(so_far, dict) else None
        if not isinstance(written, list):
            return []
        is_open = list(so_far)[-1] == "statements"
        return [Statement.model_validate(s) for s in (written[:-1] if is_open else written)]
    except ValueError:  # not JSON, or not ours: the gateway judges the whole reply at the end
        return []
