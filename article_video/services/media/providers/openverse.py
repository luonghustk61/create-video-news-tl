from __future__ import annotations

import uuid

from article_video.schemas import MediaCandidate, ScenePlan

from .base import MediaProvider


class OpenverseProvider(MediaProvider):
    name = "openverse"
    api_url = "https://api.openverse.org/v1/images/"

    def search(self, scene: ScenePlan, limit: int = 8) -> list[MediaCandidate]:
        query = scene.search_queries[0] if scene.search_queries else scene.main_entity
        response = self.session.get(
            self.api_url,
            params={"q": query, "page_size": min(limit, 20), "mature": "false"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        return [
            MediaCandidate(
                id=uuid.uuid4().hex,
                scene_id=scene.id,
                original_url=str(item.get("url") or ""),
                source_page_url=str(item.get("foreign_landing_url") or ""),
                source_domain=str(item.get("source") or "openverse.org"),
                title=str(item.get("title") or ""),
                caption=str(item.get("description") or ""),
                credit=str(item.get("creator") or ""),
                license_name=str(item.get("license") or "").upper(),
                license_url=str(item.get("license_url") or ""),
                width=int(item.get("width") or 0),
                height=int(item.get("height") or 0),
            )
            for item in response.json().get("results", [])
            if item.get("url")
        ]
