from __future__ import annotations

from article_video.schemas import ScenePlan

from .text_chunker import chunk_subtitle


def build_subtitle_cues(scenes: list[ScenePlan], maximum_words: int = 7) -> list[dict]:
    cues: list[dict] = []
    for scene in scenes:
        chunks = chunk_subtitle(scene.subtitle_text, maximum_words)
        if not chunks:
            continue
        weights = [max(1, len(chunk.split())) for chunk in chunks]
        total_weight = sum(weights)
        cursor = scene.start_time
        for index, (chunk, weight) in enumerate(zip(chunks, weights)):
            duration = scene.duration * weight / total_weight
            end = scene.end_time if index == len(chunks) - 1 else cursor + duration
            cues.append(
                {
                    "scene_id": scene.id,
                    "start_time": round(cursor, 3),
                    "end_time": round(end, 3),
                    "text": chunk,
                }
            )
            cursor = end
    return cues
