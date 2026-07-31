from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Fact(BaseModel):
    id: str
    claim: str
    source_quote: str
    source_url: str
    source_name: str = ""
    source_type: str = "primary_article"
    paragraph_index: int = 0
    entities: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.75, ge=0, le=1)
    verification_status: Literal["verified", "qualified", "unverified", "rejected"] = "qualified"


class FactCollection(BaseModel):
    facts: list[Fact] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
