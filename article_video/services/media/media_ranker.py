from __future__ import annotations

import html
import re

from article_video.schemas import MediaCandidate, ScenePlan


def _tokens(text: str) -> set[str]:
    clean = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return {token.lower() for token in re.findall(r"[\wÀ-ỹ'-]{3,}", clean)}


def score_candidate(candidate: MediaCandidate, scene: ScenePlan, auto_safe: bool = True) -> MediaCandidate:
    target = _tokens(
        " ".join(
            [
                scene.main_entity,
                *scene.secondary_entities,
                scene.visual_brief,
                scene.overlay_headline,
            ]
        )
    )
    metadata = _tokens(
        " ".join([candidate.title, candidate.caption, candidate.alt_text, candidate.source_domain])
    )
    overlap = len(target & metadata) / max(1, min(len(target), 12))
    candidate.semantic_score = round(min(100, overlap * 180), 2)
    candidate.metadata_score = 0
    if candidate.width >= 900 and candidate.height >= 600:
        candidate.metadata_score += 15
    if candidate.source_domain:
        candidate.metadata_score += 10
    if candidate.credit:
        candidate.metadata_score += 5
    if candidate.license_name and "review required" not in candidate.license_name.lower():
        candidate.metadata_score += 25
    if candidate.source_domain == "commons.wikimedia.org":
        candidate.metadata_score += 15
    license_penalty = 20 if auto_safe and (
        not candidate.license_name or "review required" in candidate.license_name.lower()
    ) else 0
    specific_title = candidate.title.strip()
    specificity_bonus = (
        18
        if scene.main_entity
        and scene.main_entity.lower() in specific_title.lower()
        and 4 <= len(specific_title.split()) <= 24
        else 0
    )
    candidate.final_score = round(
        max(
            0,
            0.65 * candidate.semantic_score
            + 0.35 * candidate.metadata_score
            + specificity_bonus
            - license_penalty,
        ),
        2,
    )
    if scene.main_entity and scene.main_entity.lower() not in metadata:
        candidate.validation_notes = (
            candidate.validation_notes + " Main entity is absent from metadata; visual review required."
        ).strip()
    return candidate


def rank_candidates(
    candidates: list[MediaCandidate],
    scene: ScenePlan,
    auto_safe: bool = True,
) -> list[MediaCandidate]:
    return sorted(
        (score_candidate(candidate, scene, auto_safe) for candidate in candidates),
        key=lambda candidate: candidate.final_score,
        reverse=True,
    )
