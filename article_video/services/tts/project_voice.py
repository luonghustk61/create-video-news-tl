from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable

from article_video.database import Database
from article_video.schemas import ScenePlan
from article_video.services.subtitles.ass_renderer import render_ass
from article_video.services.subtitles.subtitle_builder import build_subtitle_cues

from .omnivoice_service import OmniVoiceService


def generate_project_voice(
    project_id: str,
    scenes: list[ScenePlan],
    voice_id: str,
    language: str,
    project_root: Path,
    database: Database,
    progress: Callable[[int, str], None] | None = None,
    service: OmniVoiceService | None = None,
) -> dict:
    tts = service or OmniVoiceService()
    audio_dir = project_root / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    cursor = 0.0
    results = []
    seed = 3101 if language.startswith("vi") else 4101
    for index, scene in enumerate(scenes):
        if progress:
            progress(round(index * 85 / max(1, len(scenes))), f"Tạo voice cảnh {index + 1}/{len(scenes)}")
        output = audio_dir / f"{scene.order_index:03d}-{scene.id}.wav"
        result = tts.synthesize(scene.speech_text, output, voice_id, language, seed)
        duration = float(result["duration"])
        scene.start_time = round(cursor, 3)
        scene.duration = round(duration, 3)
        scene.end_time = round(cursor + duration, 3)
        cursor += duration
        database.save_voice_segment(
            scene.id,
            voice_id,
            hashlib.sha256(scene.speech_text.encode("utf-8")).hexdigest(),
            output,
            duration,
            24000,
            {"seed": seed, "cached": result["cached"], "language": language},
        )
        results.append({"scene_id": scene.id, "path": str(output), **result})
    database.update_scene_timings(project_id, scenes)
    cues = build_subtitle_cues(scenes)
    database.save_subtitle_cues(cues)
    ass_path = render_ass(cues, project_root / "subtitles" / "subtitles.ass")
    if progress:
        progress(100, "Voice và subtitle đã đồng bộ")
    return {
        "voice_id": voice_id,
        "scene_count": len(results),
        "duration": round(cursor, 3),
        "segments": results,
        "ass_path": str(ass_path),
    }
