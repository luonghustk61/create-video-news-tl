from __future__ import annotations

import re
import uuid

from article_video.schemas import Fact, ScenePlan, ScriptDocument, ScriptSentence

from .duration_calculator import estimate_duration
from .speech_normalizer_en import normalize_en
from .speech_normalizer_vi import normalize_vi
from .visual_brief_generator import build_search_queries, scene_entities


def _speech_text(sentence: ScriptSentence) -> str:
    return normalize_vi(sentence.display_text) if sentence.language.startswith("vi") else normalize_en(sentence.display_text)


def _split_for_scene(sentence: ScriptSentence, maximum: float, pace: str) -> list[str]:
    estimated = estimate_duration(_speech_text(sentence), sentence.language, pace)
    if estimated <= maximum:
        return [sentence.display_text]
    clauses = [
        part.strip()
        for part in re.split(r"(?<=[,;:])\s+|\s+(?:nhưng|và|but|while)\s+", sentence.display_text)
        if part.strip()
    ]
    if len(clauses) <= 1:
        return [sentence.display_text]
    merged: list[str] = []
    for clause in clauses:
        if merged and len(clause.split()) < 6:
            merged[-1] = f"{merged[-1]} {clause}".strip()
        else:
            merged.append(clause)
    if len(merged) > 1 and len(merged[0].split()) < 6:
        merged[1] = f"{merged[0]} {merged[1]}".strip()
        merged.pop(0)
    return merged


def plan_scenes(
    script: ScriptDocument,
    facts: list[Fact],
    pace: str = "natural",
    minimum_duration: float = 3.0,
    maximum_duration: float = 6.5,
) -> list[ScenePlan]:
    facts_by_id = {fact.id: fact for fact in facts}
    scenes: list[ScenePlan] = []
    cursor = 0.0
    for sentence in script.sentences:
        entities = scene_entities(sentence, facts_by_id)
        source_claim = " ".join(
            facts_by_id[fact_id].claim for fact_id in sentence.fact_ids if fact_id in facts_by_id
        )
        for part in _split_for_scene(sentence, maximum_duration, pace):
            speech = normalize_vi(part) if sentence.language.startswith("vi") else normalize_en(part)
            estimated = estimate_duration(speech, sentence.language, pace)
            duration = max(minimum_duration, min(maximum_duration, estimated + 0.35))
            headline = part.strip(" .!?")[:64]
            label = "THEO NGUỒN" if sentence.sentence_type == "attributed_claim" else "TIN BÓNG ĐÁ"
            main_entity = entities[0] if entities else ""
            scene = ScenePlan(
                id=uuid.uuid4().hex,
                order_index=len(scenes),
                start_time=round(cursor, 3),
                end_time=round(cursor + duration, 3),
                duration=round(duration, 3),
                voice_text=part,
                speech_text=speech,
                subtitle_text=part,
                overlay_label=label,
                overlay_headline=headline,
                fact_ids=list(sentence.fact_ids),
                visual_brief=f"Minh họa chính xác cho: {source_claim or part}",
                main_entity=main_entity,
                secondary_entities=entities[1:],
                preferred_media_types=["image", "video"],
                forbidden_visuals=["wrong person", "wrong club", "unrelated logo"],
                search_queries=build_search_queries(main_entity, source_claim or part),
            )
            scenes.append(scene)
            cursor += duration
    return scenes
