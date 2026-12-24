"""What the chat's model must return: statements, each with the words it rests on.

The statements come before the verdict, so that the model has looked before it says whether the
question is answered.
"""

from typing import Literal

from pydantic import BaseModel, Field


class Quote(BaseModel):
    source: str = Field(description="the label of the source, such as P2, W7 or 4.1")
    words: str = Field(description="words copied exactly from that source, a whole line of it")


class Statement(BaseModel):
    text: str = Field(description="one short plain sentence for the officer")
    quotes: list[Quote] = Field(description="what the sentence rests on: at least one")


class ChatReply(BaseModel):
    statements: list[Statement] = Field(description="at most six; none if no source says it")
    verdict: Literal["answered", "partly", "not_found", "declined"] = Field(
        description="how far the statements answer the question"
    )
