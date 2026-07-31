from __future__ import annotations

import json
import math
import struct
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from article_video.database import Database
from article_video.services.article_extractor import extract_article_html
from article_video.services.fact_extractor import deterministic_facts
from article_video.services.fact_verifier import verify_facts
from article_video.services.media.media_pipeline import MediaPipeline
from article_video.services.render.ffmpeg_renderer import FFmpegRenderer
from article_video.services.render.timeline_builder import build_timeline
from article_video.services.scene_planner import plan_scenes
from article_video.services.script_auditor import audit_script
from article_video.services.script_writer import write_script
from article_video.services.subtitles.ass_renderer import render_ass
from article_video.services.subtitles.subtitle_builder import build_subtitle_cues


def tone(path: Path, duration: float, rate: int = 24000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        frames = []
        for index in range(round(duration * rate)):
            t = index / rate
            envelope = min(1.0, t * 12, max(0.0, (duration - t) * 12))
            sample = int(5200 * envelope * math.sin(2 * math.pi * 185 * t))
            frames.append(struct.pack("<h", sample))
        output.writeframes(b"".join(frames))


def main() -> int:
    output_root = ROOT / ".work" / "e2e"
    output_root.mkdir(parents=True, exist_ok=True)
    fixture = ROOT / "tests" / "fixtures" / "sample_article.html"
    article = extract_article_html(
        fixture.read_text(encoding="utf-8"),
        "https://news.example/newcastle-transfer",
        output_root / "article.html",
    )
    database = Database(output_root / "e2e.db")
    project_id = database.create_project(article.url, "vi", "auto_safe")
    database.save_article(project_id, article)
    facts = verify_facts(deterministic_facts(article).facts)
    database.replace_facts(project_id, facts)
    script = audit_script(write_script(facts, "vi", duration=30), facts)
    if not script.render_allowed:
        raise RuntimeError("E2E fixture script failed audit")
    database.save_script(project_id, script)
    scenes = plan_scenes(script, facts)
    database.replace_scenes(project_id, scenes)

    media_pipeline = MediaPipeline()
    for scene in scenes:
        candidates, selected = media_pipeline.select_or_graphic(
            scene,
            article,
            facts,
            output_root / project_id / "media" / "graphics",
            include_external=False,
        )
        database.replace_media_candidates(scene.id, candidates, selected)

    cursor = 0.0
    for scene in scenes:
        audio_path = output_root / project_id / "audio" / f"{scene.order_index:03d}.wav"
        tone(audio_path, scene.duration)
        scene.start_time = cursor
        scene.end_time = cursor + scene.duration
        cursor = scene.end_time
        database.save_voice_segment(
            scene.id,
            "mock-consistent-news",
            f"fixture-{scene.id}",
            audio_path,
            scene.duration,
            24000,
            {"mock": True, "consistent_voice": True},
        )
    database.update_scene_timings(project_id, scenes)
    cues = build_subtitle_cues(scenes)
    database.save_subtitle_cues(cues)
    ass = render_ass(cues, output_root / project_id / "subtitles" / "subtitles.ass")
    bundle = database.project_bundle(project_id)
    timeline = build_timeline(bundle)
    output = output_root / "e2e-fixture.mp4"
    result = FFmpegRenderer().render(
        timeline,
        ass,
        output,
        output_root / project_id / "render_work",
    )
    report = {
        "project_id": project_id,
        "facts": len(facts),
        "scenes": len(scenes),
        **result,
    }
    (output_root / "e2e-result.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
