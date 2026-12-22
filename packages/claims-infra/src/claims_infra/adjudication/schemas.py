"""Structured-output schemas for the adjudication tasks.

Every answer names a clause and quotes it. The quote is checked word for word against the clause
index in claims_core.citations before the answer can change an amount (AGENTS.md rule 3).
`str | None` fields have no default, so the model must say null rather than leave one out.
"""

from typing import Literal

from pydantic import BaseModel, Field

CategoryName = Literal[
    "room_rent", "nursing", "doctor_visits", "surgeon", "anaesthetist", "ot", "pharmacy",
    "implants", "consumables", "diagnostics", "non_payable", "unknown",
]  # fmt: skip
UNKNOWN = "unknown"

_QUOTE = "words copied exactly from that clause's text, naming the category or item"
_CONFIDENCE = "how sure you are, from 0 to 1"


class LinePlacement(BaseModel):
    line: int = Field(description="the line's number in the list")
    category: CategoryName = Field(description="the policy category, or unknown if none fits")
    item: str | None = Field(
        description="for non_payable only: the item as clause 5.1 words it; otherwise null"
    )
    clause_id: str = Field(description="the clause the category comes from, e.g. 4.2")
    quote: str = Field(description=_QUOTE)
    confidence: float = Field(ge=0, le=1, description=_CONFIDENCE)


class LinePlacements(BaseModel):
    lines: list[LinePlacement] = Field(description="one entry per bill line, in the same order")


class ClauseReading(BaseModel):
    applies: bool = Field(description="your answer to the question")
    item: str | None = Field(
        description="when applies is true: the listed condition or exclusion exactly as the "
        "clause words it; otherwise null"
    )
    clause_id: str = Field(description="the clause your answer relies on")
    quote: str = Field(description="words copied exactly from that clause that support the answer")
    confidence: float = Field(ge=0, le=1, description=_CONFIDENCE)
