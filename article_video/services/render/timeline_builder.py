from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from article_video.services.visual_brief_generator import meaningful_entities

@dataclass
class TimelineScene:
    scene_id: str
    order_index: int
    duration: float
    media_path: Path
    media_type: str
    audio_path: Path
    overlay_label: str
    overlay_headline: str
    caption: str = ""
    entity: str = ""


def build_timeline(bundle: dict) -> list[TimelineScene]:
    media_by_scene = {}
    for item in bundle.get("media", []):
        if item.get("selected"):
            media_by_scene[item["scene_id"]] = item
    voice_by_scene = {item["scene_id"]: item for item in bundle.get("voice_segments", [])}
    timeline = []
    for scene in bundle.get("scenes", []):
        media = media_by_scene.get(scene["id"])
        voice = voice_by_scene.get(scene["id"])
        metadata = json.loads(scene.get("metadata_json") or "{}")
        entities = meaningful_entities(
            [metadata.get("main_entity", ""), *metadata.get("secondary_entities", [])]
        )
        if not media or not media.get("local_path"):
            raise ValueError(f"Cảnh {scene['order_index'] + 1} chưa có media local đã duyệt")
        if not voice or not voice.get("local_path"):
            raise ValueError(f"Cảnh {scene['order_index'] + 1} chưa có voice")
        timeline.append(
            TimelineScene(
                scene_id=scene["id"],
                order_index=scene["order_index"],
                duration=float(voice["duration"]),
                media_path=Path(media["local_path"]),
                media_type=media["media_type"],
                audio_path=Path(voice["local_path"]),
                overlay_label=scene["overlay_label"],
                overlay_headline=scene["overlay_headline"],
                caption=scene.get("subtitle_text", ""),
                entity=entities[0] if entities else "",
            )
        )
    if not timeline:
        raise ValueError("Storyboard chưa có cảnh để render")
    return timeline
