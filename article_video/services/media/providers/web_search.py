from __future__ import annotations

from article_video.schemas import MediaCandidate, ScenePlan

from .base import MediaProvider


class WebSearchProvider(MediaProvider):
    name = "web_search"

    def search(self, scene: ScenePlan, limit: int = 8) -> list[MediaCandidate]:
        # Kept as a provider boundary for optional user-configured engines.
        # Auto-safe mode must not scrape unknown-license images.
        return []
