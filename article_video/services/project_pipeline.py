from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from article_video.config import load_config, resolve_project_path
from article_video.database import Database
from article_video.discovery import choose_ollama_models, discover_ollama_models
from article_video.security import validate_public_url

from .article_extractor import extract_article
from .fact_extractor import extract_facts
from .fact_verifier import verify_facts
from .ollama_client import OllamaClient
from .script_auditor import audit_script
from .script_repair import repair_script
from .script_writer import write_script
from .scene_planner import plan_scenes
from .subtitles.subtitle_builder import build_subtitle_cues
from .media.media_pipeline import MediaPipeline


class ProjectPipeline:
    def __init__(
        self,
        database: Database | None = None,
        config: dict[str, Any] | None = None,
        ollama_client: OllamaClient | None = None,
    ):
        self.config = config or load_config()
        self.database = database or Database()
        self.ollama_client = ollama_client
        if ollama_client is None:
            model = None
            try:
                discovered = discover_ollama_models(self.config["ollama"]["base_url"])
                configured_model = self.config["ollama"].get("text_model", "auto")
                model = (
                    configured_model
                    if configured_model != "auto"
                    else choose_ollama_models(discovered["names"])["text"]
                )
            except Exception:
                model = None
            if model:
                self.ollama_client = OllamaClient(
                    base_url=self.config["ollama"]["base_url"],
                    model=model,
                    timeout=int(self.config["ollama"].get("timeout_seconds", 300)),
                )

    def _project_root(self, project_id: str) -> Path:
        projects = resolve_project_path(self.config, self.config["app"]["projects_dir"])
        root = projects / project_id
        (root / "logs").mkdir(parents=True, exist_ok=True)
        (root / "source").mkdir(parents=True, exist_ok=True)
        return root

    @staticmethod
    def _write_json(path: Path, value: Any) -> None:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    def analyze(
        self,
        url: str,
        language: str = "vi",
        duration: int | None = None,
        pace: str = "natural",
        mode: str = "auto_safe",
    ) -> dict[str, Any]:
        url = validate_public_url(url)
        project_id = self.database.create_project(url, language, mode)
        root = self._project_root(project_id)
        try:
            article = extract_article(url, root / "source" / "article.html")
            self.database.save_article(project_id, article)
            self._write_json(root / "logs" / "extraction.json", asdict(article))

            fact_result = extract_facts(article, self.ollama_client)
            facts = verify_facts(fact_result.facts)
            self.database.replace_facts(project_id, facts)
            self._write_json(
                root / "logs" / "facts.json",
                {"facts": [fact.model_dump() for fact in facts], "warnings": fact_result.warnings},
            )

            script = write_script(facts, language=language, duration=duration, pace=pace)
            script = audit_script(script, facts)
            for _ in range(2):
                if script.render_allowed:
                    break
                script = repair_script(script, facts)
                script = audit_script(script, facts)
            self.database.save_script(project_id, script)
            self._write_json(root / "logs" / "script.json", script.model_dump())
            scenes = plan_scenes(
                script,
                facts,
                pace=pace,
                minimum_duration=float(self.config["scenes"]["min_duration"]),
                maximum_duration=float(self.config["scenes"]["max_duration"]),
            )
            self.database.replace_scenes(project_id, scenes)
            subtitle_cues = build_subtitle_cues(
                scenes,
                int(self.config["subtitle"]["maximum_words_per_chunk"]),
            )
            self.database.save_subtitle_cues(subtitle_cues)
            self._write_json(root / "logs" / "scene_plan.json", [scene.model_dump() for scene in scenes])
            self._write_json(root / "logs" / "subtitles.json", subtitle_cues)
            media_pipeline = MediaPipeline(
                float(self.config["media"]["auto_accept_score"]),
                float(self.config["media"]["manual_review_score"]),
            )
            media_log = []
            for scene in scenes:
                candidates, approved = media_pipeline.select_or_graphic(
                    scene,
                    article,
                    facts,
                    root / "media" / "graphics",
                    include_external=False,
                )
                self.database.replace_media_candidates(scene.id, candidates, approved)
                media_log.append(
                    {
                        "scene_id": scene.id,
                        "selected_id": approved.id,
                        "candidates": [item.model_dump() for item in candidates],
                    }
                )
            self._write_json(root / "logs" / "media_candidates.json", media_log)
            bundle = self.database.project_bundle(project_id) or {}
            bundle["warnings"] = article.warnings + fact_result.warnings
            return bundle
        except Exception as exc:
            self.database.update_project_status(project_id, "failed", str(exc))
            self._write_json(
                root / "logs" / "pipeline_error.json",
                {"type": type(exc).__name__, "message": str(exc)},
            )
            raise
