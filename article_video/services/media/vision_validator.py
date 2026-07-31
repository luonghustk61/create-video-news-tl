from __future__ import annotations

from article_video.schemas import MediaCandidate, ScenePlan


def validate_without_vision(candidate: MediaCandidate, scene: ScenePlan) -> MediaCandidate:
    candidate.vision_score = 0
    note = "Vision model unavailable; decision uses source metadata and semantic score."
    candidate.validation_notes = f"{candidate.validation_notes} {note}".strip()
    if scene.main_entity and scene.main_entity.lower() not in (
        f"{candidate.title} {candidate.caption} {candidate.alt_text}".lower()
    ):
        candidate.approved = False
    return candidate
