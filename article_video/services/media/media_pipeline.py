from __future__ import annotations

import uuid
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from PIL import Image

from article_video.models import ArticleDocument
from article_video.schemas import Fact, MediaCandidate, ScenePlan
from article_video.security import validate_public_url
from article_video.services.graphics.card_renderer import render_fact_card

from .media_ranker import rank_candidates
from .providers.article_media import ArticleMediaProvider
from .providers.openverse import OpenverseProvider
from .providers.wikimedia import WikimediaProvider
from .providers.web_search import WebSearchProvider
from .vision_validator import validate_without_vision


class MediaPipeline:
    def __init__(self, auto_accept_score: float = 80, manual_review_score: float = 65):
        self.auto_accept_score = auto_accept_score
        self.manual_review_score = manual_review_score
        self.used_urls: dict[str, int] = {}

    def search(
        self,
        scene: ScenePlan,
        article: ArticleDocument,
        include_external: bool = True,
    ) -> list[MediaCandidate]:
        candidates: list[MediaCandidate] = []
        try:
            candidates.extend(ArticleMediaProvider(article).search(scene))
        except Exception:
            pass
        article_ranked = rank_candidates(candidates, scene, auto_safe=True)
        article_is_useful = any(item.semantic_score >= 20 for item in article_ranked[:5])
        providers = (
            [WebSearchProvider(), WikimediaProvider(), OpenverseProvider()]
            if include_external and scene.main_entity and not article_is_useful
            else []
        )
        for provider in providers:
            try:
                candidates.extend(provider.search(scene))
            except Exception:
                continue
        unique: dict[str, MediaCandidate] = {}
        for candidate in candidates:
            key = candidate.original_url.split("?", 1)[0].lower()
            if key and key not in unique:
                unique[key] = candidate
        ranked = rank_candidates(list(unique.values()), scene, auto_safe=True)
        for candidate in ranked:
            candidate.final_score = max(
                0,
                candidate.final_score
                - 18 * self.used_urls.get(candidate.original_url, 0),
            )
        ranked.sort(key=lambda candidate: candidate.final_score, reverse=True)
        for candidate in ranked:
            candidate.approved = candidate.final_score >= self.auto_accept_score
            validate_without_vision(candidate, scene)
        return ranked

    def select_or_graphic(
        self,
        scene: ScenePlan,
        article: ArticleDocument,
        facts: list[Fact],
        graphic_dir: Path,
        include_external: bool = False,
    ) -> tuple[list[MediaCandidate], MediaCandidate]:
        ranked = self.search(scene, article, include_external=include_external)
        approved = None
        for candidate in ranked[:18]:
            if candidate.media_type != "image":
                continue
            if not candidate.local_path and not self._download_image(
                candidate, graphic_dir.parent / "downloads"
            ):
                candidate.approved = False
                candidate.validation_notes += " Download or image validation failed."
                continue
            metadata = " ".join(
                [candidate.title, candidate.caption, candidate.alt_text]
            ).lower()
            entity_match = bool(
                scene.main_entity and scene.main_entity.lower() in metadata
            )
            if not scene.main_entity:
                entity_match = any(
                    entity and entity.lower() in metadata
                    for entity in scene.secondary_entities[:2]
                )
            article_source = candidate.source_domain in {
                urlparse(article.canonical_url).netloc,
                urlparse(article.url).netloc,
            }
            if (
                entity_match
                or (article_source and candidate.semantic_score >= 20)
                or (article_source and not scene.main_entity)
            ):
                candidate.final_score = max(candidate.final_score, 84 if entity_match else 80)
                candidate.approved = True
                approved = candidate
                break
        if approved:
            if approved.original_url:
                self.used_urls[approved.original_url] = (
                    self.used_urls.get(approved.original_url, 0) + 1
                )
            return ranked, approved
        path = render_fact_card(scene, facts, graphic_dir / f"{scene.id}.png")
        graphic = MediaCandidate(
            id=uuid.uuid4().hex,
            scene_id=scene.id,
            media_type="graphic",
            local_path=str(path),
            source_page_url=article.canonical_url,
            source_domain="local-graphic",
            title=scene.overlay_headline,
            caption=scene.visual_brief,
            credit="Article Video Tool",
            license_name="Generated locally from verified facts",
            width=1080,
            height=1920,
            metadata_score=100,
            semantic_score=100,
            final_score=100,
            validation_notes="Safe graphic fallback; no uncertain identity claim.",
            approved=True,
        )
        ranked.append(graphic)
        return ranked, graphic

    @staticmethod
    def _download_image(candidate: MediaCandidate, destination: Path) -> bool:
        if not candidate.original_url:
            return False
        destination.mkdir(parents=True, exist_ok=True)
        session = requests.Session()
        session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 Chrome/126 Safari/537.36"
                ),
                "Referer": candidate.source_page_url or candidate.original_url,
            }
        )
        url = candidate.original_url
        response = None
        try:
            for _ in range(5):
                validate_public_url(url)
                response = session.get(url, timeout=15, stream=True, allow_redirects=False)
                if response.is_redirect:
                    url = urljoin(url, response.headers["Location"])
                    response.close()
                    continue
                response.raise_for_status()
                break
            if response is None or response.is_redirect:
                return False
            mime = response.headers.get("Content-Type", "").split(";")[0].lower()
            extension = { "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp" }.get(mime)
            if not extension:
                return False
            path = destination / f"{candidate.id}{extension}"
            received = 0
            with path.open("wb") as output:
                for chunk in response.iter_content(64 * 1024):
                    received += len(chunk)
                    if received > 20 * 1024 * 1024:
                        output.close()
                        path.unlink(missing_ok=True)
                        return False
                    output.write(chunk)
            with Image.open(path) as image:
                image.load()
                width, height = image.size
                if width < 640 or height < 360 or max(width / height, height / width) > 3.2:
                    path.unlink(missing_ok=True)
                    return False
                if image.convert("L").entropy() < 2.2:
                    path.unlink(missing_ok=True)
                    return False
                candidate.width = width
                candidate.height = height
            candidate.local_path = str(path)
            candidate.validation_notes += (
                f" Downloaded and decoded successfully at {candidate.width}x{candidate.height}."
            )
            return True
        except Exception:
            return False
        finally:
            if response is not None:
                response.close()
