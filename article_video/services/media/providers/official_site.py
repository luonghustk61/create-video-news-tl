from __future__ import annotations

from article_video.schemas import MediaCandidate, ScenePlan

from .base import MediaProvider


class OfficialSiteProvider(MediaProvider):
    name = "official_site"

    def search(self, scene: ScenePlan, limit: int = 8) -> list[MediaCandidate]:
        # Official sources require club-specific discovery. Returning no unverified
        # result is intentionally safer than pretending a search hit is official.
        return []
