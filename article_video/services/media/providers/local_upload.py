from __future__ import annotations

import uuid
from pathlib import Path

from article_video.schemas import MediaCandidate, ScenePlan

from .base import MediaProvider


class LocalUploadProvider(MediaProvider):
    name = "local_upload"

    def __init__(self, path: Path):
        super().__init__()
        self.path = path

    def search(self, scene: ScenePlan, limit: int = 8) -> list[MediaCandidate]:
        if not self.path.exists():
            return []
        return [
            MediaCandidate(
                id=uuid.uuid4().hex,
                scene_id=scene.id,
                media_type="video" if self.path.suffix.lower() in {".mp4", ".mov", ".webm"} else "image",
                local_path=str(self.path),
                source_domain="local-upload",
                title=self.path.name,
                license_name="User supplied",
                approved=True,
                manually_selected=True,
                final_score=100,
            )
        ]
