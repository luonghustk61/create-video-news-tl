from __future__ import annotations

from pydantic import BaseModel, Field


class ScenePlan(BaseModel):
    id: str
    order_index: int
    start_time: float = 0
    end_time: float = 0
    duration: float
    voice_text: str
    speech_text: str
    subtitle_text: str
    overlay_label: str = ""
    overlay_headline: str = ""
    fact_ids: list[str] = Field(default_factory=list)
    visual_brief: str
    main_entity: str = ""
    secondary_entities: list[str] = Field(default_factory=list)
    club: str = ""
    competition: str = ""
    event: str = ""
    location: str = ""
    time_context: str = ""
    preferred_media_types: list[str] = Field(default_factory=lambda: ["image"])
    forbidden_visuals: list[str] = Field(default_factory=list)
    search_queries: list[str] = Field(default_factory=list)
    status: str = "planned"
