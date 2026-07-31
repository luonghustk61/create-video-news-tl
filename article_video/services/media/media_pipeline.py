from __future__ import annotations

import uuid
from pathlib import Path
from urllib.parse import urljoin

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
from .vision_validator import validate_without_vision


class MediaPipeline:
    def __init__(self, auto_accept_score: float = 80, manual_review_score: float = 65):
        self.auto_accept_score = auto_accept_score
        self.manual_review_score = manual_review_score

    def search(
        self,
        scene: ScenePlan,
        article: ArticleDocument,
        include_external: bool = True,
    ) -> list[MediaCandidate]:
        providers = [ArticleMediaProvider(article)]
        if include_external:
            providers.extend([WikimediaProvider(), OpenverseProvider()])
        candidates: list[MediaCandidate] = []
        for provider in providers:
            try:
                candidates.extend(provider.search(scene))
            except Exception:
                continue
        ranked = rank_candidates(candidates, scene, auto_safe=True)
        for candidate in ranked:
            validate_without_vision(candidate, scene)
            candidate.approved = candidate.final_score >= self.auto_accept_score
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
        approved = next((item for item in ranked if item.approved), None)
        if approved:
            if approved.local_path or self._download_image(
                approved, graphic_dir.parent / "downloads"
            ):
                return ranked, approved
            approved.approved = False
            approved.validation_notes += " Download or image validation failed."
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
                image.verify()
            candidate.local_path = str(path)
            return True
        except Exception:
            return False
        finally:
            if response is not None:
                response.close()
