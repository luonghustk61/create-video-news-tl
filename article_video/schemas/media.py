from __future__ import annotations

from pydantic import BaseModel


class MediaCandidate(BaseModel):
    id: str
    scene_id: str
    media_type: str = "image"
    original_url: str = ""
    local_path: str = ""
    source_page_url: str = ""
    source_domain: str = ""
    title: str = ""
    caption: str = ""
    alt_text: str = ""
    credit: str = ""
    license_name: str = ""
    license_url: str = ""
    width: int = 0
    height: int = 0
    date_context: str = ""
    metadata_score: float = 0
    semantic_score: float = 0
    vision_score: float = 0
    final_score: float = 0
    validation_notes: str = ""
    approved: bool = False
    manually_selected: bool = False
