from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


SentenceType = Literal[
    "verified_fact",
    "attributed_claim",
    "direct_quote",
    "editorial_intro",
    "transition",
    "conclusion",
]


class ScriptSentence(BaseModel):
    id: str
    order_index: int
    display_text: str
    speech_text: str
    language: str
    fact_ids: list[str] = Field(default_factory=list)
    sentence_type: SentenceType
    audit_status: Literal[
        "pending",
        "verified",
        "unsupported",
        "wrong_entity",
        "wrong_number",
        "wrong_date",
        "wrong_quote",
        "exaggeration",
        "misleading_certainty",
    ] = "pending"
    audit_notes: str = ""


class ScriptDocument(BaseModel):
    language: str
    target_duration: float
    estimated_duration: float
    sentences: list[ScriptSentence]
    audit_rounds: int = 0
    render_allowed: bool = False
