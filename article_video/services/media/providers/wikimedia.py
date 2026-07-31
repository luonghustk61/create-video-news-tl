from __future__ import annotations

import uuid

from article_video.schemas import MediaCandidate, ScenePlan

from .base import MediaProvider


class WikimediaProvider(MediaProvider):
    name = "wikimedia"
    api_url = "https://commons.wikimedia.org/w/api.php"

    def search(self, scene: ScenePlan, limit: int = 8) -> list[MediaCandidate]:
        query = scene.search_queries[0] if scene.search_queries else scene.main_entity
        response = self.session.get(
            self.api_url,
            params={
                "action": "query",
                "generator": "search",
                "gsrsearch": f"filetype:bitmap {query}",
                "gsrnamespace": 6,
                "gsrlimit": limit,
                "prop": "imageinfo",
                "iiprop": "url|size|extmetadata",
                "format": "json",
                "origin": "*",
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        candidates = []
        for page in response.json().get("query", {}).get("pages", {}).values():
            info = (page.get("imageinfo") or [{}])[0]
            metadata = info.get("extmetadata") or {}
            value = lambda key: str((metadata.get(key) or {}).get("value") or "")
            candidates.append(
                MediaCandidate(
                    id=uuid.uuid4().hex,
                    scene_id=scene.id,
                    original_url=str(info.get("url") or ""),
                    source_page_url=str(info.get("descriptionurl") or ""),
                    source_domain="commons.wikimedia.org",
                    title=str(page.get("title") or "").removeprefix("File:"),
                    caption=value("ImageDescription"),
                    credit=value("Artist"),
                    license_name=value("LicenseShortName"),
                    license_url=value("LicenseUrl"),
                    width=int(info.get("width") or 0),
                    height=int(info.get("height") or 0),
                )
            )
        return candidates
