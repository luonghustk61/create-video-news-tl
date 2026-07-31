from __future__ import annotations

import uuid
from urllib.parse import urlparse

from article_video.models import ArticleDocument
from article_video.schemas import MediaCandidate, ScenePlan

from .base import MediaProvider


class ArticleMediaProvider(MediaProvider):
    name = "article"

    def __init__(self, article: ArticleDocument):
        super().__init__()
        self.article = article

    def search(self, scene: ScenePlan, limit: int = 8) -> list[MediaCandidate]:
        return [
            MediaCandidate(
                id=uuid.uuid4().hex,
                scene_id=scene.id,
                original_url=str(item.get("url", "")),
                source_page_url=self.article.canonical_url,
                source_domain=urlparse(self.article.canonical_url).netloc,
                title=self.article.title,
                caption=str(item.get("caption", "")),
                alt_text=str(item.get("alt", "")),
                credit=str(item.get("credit", "")),
                license_name="Article source — review required",
                validation_notes="Media extracted from the source article.",
            )
            for item in self.article.images[:limit]
            if item.get("url")
        ]
