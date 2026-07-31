from __future__ import annotations

import html
import json
import uuid
from urllib.parse import quote_plus, urlparse

from bs4 import BeautifulSoup

from article_video.schemas import MediaCandidate, ScenePlan

from .base import MediaProvider


class WebSearchProvider(MediaProvider):
    name = "web_search"

    def search(self, scene: ScenePlan, limit: int = 10) -> list[MediaCandidate]:
        query = scene.search_queries[0] if scene.search_queries else scene.main_entity
        response = self.session.get(
            f"https://www.bing.com/images/search?q={quote_plus(query)}&form=HDRSC2&first=1",
            timeout=self.timeout,
        )
        response.raise_for_status()
        candidates: list[MediaCandidate] = []
        seen: set[str] = set()
        soup = BeautifulSoup(response.text, "html.parser")
        for anchor in soup.select("a.iusc"):
            raw = anchor.get("m")
            if not raw:
                continue
            try:
                metadata = json.loads(html.unescape(raw))
            except (TypeError, ValueError):
                continue
            image_url = str(metadata.get("murl") or "")
            if not image_url or image_url in seen:
                continue
            seen.add(image_url)
            source_page = str(metadata.get("purl") or "")
            candidates.append(
                MediaCandidate(
                    id=uuid.uuid4().hex,
                    scene_id=scene.id,
                    original_url=image_url,
                    source_page_url=source_page,
                    source_domain=urlparse(source_page or image_url).netloc,
                    title=str(metadata.get("t") or metadata.get("desc") or query),
                    caption=str(metadata.get("desc") or ""),
                    alt_text=str(metadata.get("t") or ""),
                    license_name="Web source — editorial review required",
                    width=int(metadata.get("w") or 0),
                    height=int(metadata.get("h") or 0),
                    validation_notes=(
                        "Bing image result; source page and publishing rights must be reviewed."
                    ),
                )
            )
            if len(candidates) >= limit:
                break
        return candidates
