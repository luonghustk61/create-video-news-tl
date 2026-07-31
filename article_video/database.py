from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import load_config, resolve_project_path
from .models import ArticleDocument
from .schemas import Fact, MediaCandidate, ScenePlan, ScriptDocument


SCHEMA_VERSION = 2


class Database:
    def __init__(self, path: Path | None = None):
        config = load_config()
        configured = config["app"]["database_url"].removeprefix("sqlite:///")
        self.path = path or resolve_project_path(config, configured)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.migrate()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def migrate(self) -> None:
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, source_url TEXT NOT NULL,
                    language TEXT NOT NULL, mode TEXT NOT NULL, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    error_message TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS articles (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL UNIQUE,
                    canonical_url TEXT, publisher TEXT, title TEXT, subtitle TEXT,
                    author TEXT, published_at TEXT, updated_at TEXT, body TEXT,
                    metadata_json TEXT NOT NULL, warnings_json TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS article_sources (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, url TEXT NOT NULL,
                    name TEXT, source_type TEXT, content TEXT, metadata_json TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS facts (
                    id TEXT NOT NULL, project_id TEXT NOT NULL, claim TEXT NOT NULL,
                    source_quote TEXT NOT NULL, source_url TEXT NOT NULL, source_name TEXT,
                    source_type TEXT, paragraph_index INTEGER, entities_json TEXT NOT NULL,
                    confidence REAL NOT NULL, verification_status TEXT NOT NULL, created_at TEXT NOT NULL,
                    PRIMARY KEY(project_id, id),
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS script_versions (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, version INTEGER NOT NULL,
                    language TEXT NOT NULL, target_duration REAL, estimated_duration REAL,
                    audit_rounds INTEGER, render_allowed INTEGER, created_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS script_sentences (
                    id TEXT PRIMARY KEY, script_version_id TEXT NOT NULL, project_id TEXT NOT NULL,
                    order_index INTEGER NOT NULL, display_text TEXT NOT NULL, speech_text TEXT NOT NULL,
                    language TEXT NOT NULL, fact_ids_json TEXT NOT NULL, sentence_type TEXT NOT NULL,
                    audit_status TEXT NOT NULL, audit_notes TEXT NOT NULL,
                    FOREIGN KEY(script_version_id) REFERENCES script_versions(id) ON DELETE CASCADE,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS scenes (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, order_index INTEGER NOT NULL,
                    start_time REAL, end_time REAL, duration REAL, voice_text TEXT, speech_text TEXT,
                    subtitle_text TEXT, overlay_label TEXT, overlay_headline TEXT,
                    fact_ids_json TEXT NOT NULL, visual_brief TEXT, search_queries_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL, status TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS media_candidates (
                    id TEXT PRIMARY KEY, scene_id TEXT NOT NULL, media_type TEXT, original_url TEXT,
                    local_path TEXT, source_page_url TEXT, source_domain TEXT, title TEXT, caption TEXT,
                    alt_text TEXT, credit TEXT, license_name TEXT, license_url TEXT, width INTEGER,
                    height INTEGER, date_context TEXT, metadata_score REAL, semantic_score REAL,
                    vision_score REAL, final_score REAL, validation_notes TEXT, approved INTEGER,
                    manually_selected INTEGER, metadata_json TEXT NOT NULL,
                    FOREIGN KEY(scene_id) REFERENCES scenes(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS approved_media (
                    id TEXT PRIMARY KEY, scene_id TEXT NOT NULL UNIQUE, media_candidate_id TEXT,
                    locked INTEGER NOT NULL DEFAULT 0, approved_at TEXT NOT NULL,
                    FOREIGN KEY(scene_id) REFERENCES scenes(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS voice_segments (
                    id TEXT PRIMARY KEY, scene_id TEXT NOT NULL, voice_id TEXT, speech_hash TEXT,
                    local_path TEXT, duration REAL, sample_rate INTEGER, status TEXT, metadata_json TEXT NOT NULL,
                    FOREIGN KEY(scene_id) REFERENCES scenes(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS subtitle_cues (
                    id TEXT PRIMARY KEY, scene_id TEXT NOT NULL, start_time REAL, end_time REAL,
                    text TEXT NOT NULL, style TEXT, metadata_json TEXT NOT NULL,
                    FOREIGN KEY(scene_id) REFERENCES scenes(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS render_jobs (
                    id TEXT PRIMARY KEY, project_id TEXT NOT NULL, status TEXT, progress REAL,
                    output_path TEXT, ffmpeg_command_json TEXT NOT NULL, validation_json TEXT NOT NULL,
                    error_message TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS pronunciation_entries (
                    id TEXT PRIMARY KEY, language TEXT NOT NULL, display_text TEXT NOT NULL,
                    speech_text TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    UNIQUE(language, display_text)
                );
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                """
            )
            project_columns = {
                row["name"] for row in db.execute("PRAGMA table_info(projects)").fetchall()
            }
            if "error_message" not in project_columns:
                db.execute(
                    "ALTER TABLE projects ADD COLUMN error_message TEXT NOT NULL DEFAULT ''"
                )
            fact_columns = db.execute("PRAGMA table_info(facts)").fetchall()
            fact_primary_key = [
                row["name"] for row in sorted(fact_columns, key=lambda row: row["pk"]) if row["pk"]
            ]
            if fact_primary_key == ["id"]:
                db.executescript(
                    """
                    CREATE TABLE facts_v2_migration (
                        id TEXT NOT NULL, project_id TEXT NOT NULL, claim TEXT NOT NULL,
                        source_quote TEXT NOT NULL, source_url TEXT NOT NULL, source_name TEXT,
                        source_type TEXT, paragraph_index INTEGER, entities_json TEXT NOT NULL,
                        confidence REAL NOT NULL, verification_status TEXT NOT NULL,
                        created_at TEXT NOT NULL, PRIMARY KEY(project_id, id),
                        FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
                    );
                    INSERT INTO facts_v2_migration SELECT * FROM facts;
                    ALTER TABLE facts RENAME TO facts_legacy_v1;
                    ALTER TABLE facts_v2_migration RENAME TO facts;
                    """
                )
            db.execute(
                "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
                (SCHEMA_VERSION, self._now()),
            )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def create_project(self, source_url: str, language: str = "vi", mode: str = "auto_safe") -> str:
        project_id = uuid.uuid4().hex
        now = self._now()
        with self.connect() as db:
            db.execute(
                """INSERT INTO projects
                   (id, title, source_url, language, mode, status, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (project_id, "Untitled project", source_url, language, mode, "created", now, now),
            )
        return project_id

    def update_project_status(self, project_id: str, status: str, error_message: str = "") -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE projects SET status=?, error_message=?, updated_at=? WHERE id=?",
                (status, error_message[:1000], self._now(), project_id),
            )

    def save_article(self, project_id: str, article: ArticleDocument) -> None:
        article_id = uuid.uuid4().hex
        metadata = {
            "headings": article.headings,
            "quotes": article.quotes,
            "images": article.images,
            "videos": article.videos,
            "outbound_links": article.outbound_links,
            "raw_html_path": article.raw_html_path,
        }
        with self.connect() as db:
            db.execute(
                """
                INSERT INTO articles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                  canonical_url=excluded.canonical_url, publisher=excluded.publisher,
                  title=excluded.title, subtitle=excluded.subtitle, author=excluded.author,
                  published_at=excluded.published_at, updated_at=excluded.updated_at,
                  body=excluded.body, metadata_json=excluded.metadata_json,
                  warnings_json=excluded.warnings_json
                """,
                (
                    article_id, project_id, article.canonical_url, article.publisher, article.title,
                    article.subtitle, article.author, article.published_at, article.updated_at,
                    article.text, json.dumps(metadata, ensure_ascii=False),
                    json.dumps(article.warnings, ensure_ascii=False),
                ),
            )
            db.execute(
                "UPDATE projects SET title=?, status='article_ready', updated_at=? WHERE id=?",
                (article.title, self._now(), project_id),
            )

    def replace_facts(self, project_id: str, facts: list[Fact]) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM facts WHERE project_id=?", (project_id,))
            for fact in facts:
                db.execute(
                    "INSERT INTO facts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        fact.id, project_id, fact.claim, fact.source_quote, fact.source_url,
                        fact.source_name, fact.source_type, fact.paragraph_index,
                        json.dumps(fact.entities, ensure_ascii=False), fact.confidence,
                        fact.verification_status, self._now(),
                    ),
                )
            db.execute(
                "UPDATE projects SET status='facts_ready', updated_at=? WHERE id=?",
                (self._now(), project_id),
            )

    def save_script(self, project_id: str, script: ScriptDocument) -> str:
        version_id = uuid.uuid4().hex
        with self.connect() as db:
            version = db.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 FROM script_versions WHERE project_id=?",
                (project_id,),
            ).fetchone()[0]
            db.execute(
                "INSERT INTO script_versions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    version_id, project_id, version, script.language, script.target_duration,
                    script.estimated_duration, script.audit_rounds, int(script.render_allowed), self._now(),
                ),
            )
            for sentence in script.sentences:
                db.execute(
                    "INSERT INTO script_sentences VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        sentence.id, version_id, project_id, sentence.order_index,
                        sentence.display_text, sentence.speech_text, sentence.language,
                        json.dumps(sentence.fact_ids), sentence.sentence_type,
                        sentence.audit_status, sentence.audit_notes,
                    ),
                )
            db.execute(
                "UPDATE projects SET status='script_ready', updated_at=? WHERE id=?",
                (self._now(), project_id),
            )
        return version_id

    def replace_scenes(self, project_id: str, scenes: list[ScenePlan]) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM scenes WHERE project_id=?", (project_id,))
            for scene in scenes:
                metadata = scene.model_dump(
                    exclude={
                        "id", "order_index", "start_time", "end_time", "duration", "voice_text",
                        "speech_text", "subtitle_text", "overlay_label", "overlay_headline",
                        "fact_ids", "visual_brief", "search_queries", "status",
                    }
                )
                db.execute(
                    "INSERT INTO scenes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        scene.id, project_id, scene.order_index, scene.start_time, scene.end_time,
                        scene.duration, scene.voice_text, scene.speech_text, scene.subtitle_text,
                        scene.overlay_label, scene.overlay_headline, json.dumps(scene.fact_ids),
                        scene.visual_brief, json.dumps(scene.search_queries, ensure_ascii=False),
                        json.dumps(metadata, ensure_ascii=False), scene.status,
                    ),
                )
            db.execute(
                "UPDATE projects SET status='storyboard_ready', updated_at=? WHERE id=?",
                (self._now(), project_id),
            )

    def save_subtitle_cues(self, cues: list[dict[str, Any]]) -> None:
        scene_ids = list(dict.fromkeys(cue["scene_id"] for cue in cues))
        with self.connect() as db:
            for scene_id in scene_ids:
                db.execute("DELETE FROM subtitle_cues WHERE scene_id=?", (scene_id,))
            for cue in cues:
                db.execute(
                    "INSERT INTO subtitle_cues VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        uuid.uuid4().hex,
                        cue["scene_id"],
                        cue["start_time"],
                        cue["end_time"],
                        cue["text"],
                        "default",
                        "{}",
                    ),
                )

    def replace_media_candidates(
        self,
        scene_id: str,
        candidates: list[MediaCandidate],
        approved: MediaCandidate | None = None,
    ) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM media_candidates WHERE scene_id=?", (scene_id,))
            for item in candidates:
                db.execute(
                    """INSERT INTO media_candidates (
                       id, scene_id, media_type, original_url, local_path, source_page_url,
                       source_domain, title, caption, alt_text, credit, license_name,
                       license_url, width, height, date_context, metadata_score, semantic_score,
                       vision_score, final_score, validation_notes, approved, manually_selected,
                       metadata_json
                    ) VALUES (
                       ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )""",
                    (
                        item.id, item.scene_id, item.media_type, item.original_url,
                        item.local_path, item.source_page_url, item.source_domain,
                        item.title, item.caption, item.alt_text, item.credit,
                        item.license_name, item.license_url, item.width, item.height,
                        item.date_context, item.metadata_score, item.semantic_score,
                        item.vision_score, item.final_score, item.validation_notes,
                        int(item.approved), int(item.manually_selected), "{}",
                    ),
                )
            if approved:
                db.execute(
                    """
                    INSERT INTO approved_media
                      (id, scene_id, media_candidate_id, locked, approved_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(scene_id) DO UPDATE SET
                      media_candidate_id=excluded.media_candidate_id,
                      locked=excluded.locked,
                      approved_at=excluded.approved_at
                    """,
                    (
                        uuid.uuid4().hex,
                        scene_id,
                        approved.id,
                        int(approved.manually_selected),
                        self._now(),
                    ),
                )

    def save_pronunciation(self, language: str, display_text: str, speech_text: str) -> None:
        now = self._now()
        with self.connect() as db:
            db.execute(
                """
                INSERT INTO pronunciation_entries
                  (id, language, display_text, speech_text, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(language, display_text) DO UPDATE SET
                  speech_text=excluded.speech_text, updated_at=excluded.updated_at
                """,
                (uuid.uuid4().hex, language, display_text, speech_text, now, now),
            )

    def save_voice_segment(
        self,
        scene_id: str,
        voice_id: str,
        speech_hash: str,
        local_path: Path,
        duration: float,
        sample_rate: int,
        metadata: dict[str, Any],
    ) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM voice_segments WHERE scene_id=?", (scene_id,))
            db.execute(
                "INSERT INTO voice_segments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    uuid.uuid4().hex, scene_id, voice_id, speech_hash, str(local_path),
                    duration, sample_rate, "ready",
                    json.dumps(metadata, ensure_ascii=False),
                ),
            )

    def update_scene_timings(self, project_id: str, scenes: list[ScenePlan]) -> None:
        with self.connect() as db:
            for scene in scenes:
                db.execute(
                    "UPDATE scenes SET start_time=?, end_time=?, duration=? WHERE id=? AND project_id=?",
                    (scene.start_time, scene.end_time, scene.duration, scene.id, project_id),
                )
            db.execute(
                "UPDATE projects SET status='voice_ready', updated_at=? WHERE id=?",
                (self._now(), project_id),
            )

    def create_render_job(self, project_id: str) -> str:
        job_id = uuid.uuid4().hex
        now = self._now()
        with self.connect() as db:
            db.execute(
                "INSERT INTO render_jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (job_id, project_id, "queued", 0, "", "[]", "{}", "", now, now),
            )
        return job_id

    def update_render_job(
        self,
        job_id: str,
        status: str,
        progress: float,
        output_path: str = "",
        commands: list | None = None,
        validation: dict | None = None,
        error_message: str = "",
    ) -> None:
        with self.connect() as db:
            db.execute(
                """
                UPDATE render_jobs SET status=?, progress=?, output_path=?,
                  ffmpeg_command_json=?, validation_json=?, error_message=?, updated_at=?
                WHERE id=?
                """,
                (
                    status, progress, output_path,
                    json.dumps(commands or [], ensure_ascii=False),
                    json.dumps(validation or {}, ensure_ascii=False),
                    error_message[:2000], self._now(), job_id,
                ),
            )

    def render_job(self, job_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM render_jobs WHERE id=?", (job_id,)).fetchone()
            return dict(row) if row else None

    def list_pronunciations(self, language: str) -> dict[str, str]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT display_text, speech_text FROM pronunciation_entries WHERE language=?",
                (language,),
            )
            return {row["display_text"]: row["speech_text"] for row in rows}

    def list_projects(self) -> list[dict[str, Any]]:
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM projects ORDER BY updated_at DESC")]

    def project_id_for_scene(self, scene_id: str) -> str | None:
        with self.connect() as db:
            row = db.execute("SELECT project_id FROM scenes WHERE id=?", (scene_id,)).fetchone()
            return str(row["project_id"]) if row else None

    def select_media(self, scene_id: str, candidate_id: str, locked: bool = True) -> bool:
        with self.connect() as db:
            candidate = db.execute(
                "SELECT id FROM media_candidates WHERE id=? AND scene_id=?",
                (candidate_id, scene_id),
            ).fetchone()
            if not candidate:
                return False
            db.execute(
                """
                INSERT INTO approved_media(id, scene_id, media_candidate_id, locked, approved_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(scene_id) DO UPDATE SET
                  media_candidate_id=excluded.media_candidate_id,
                  locked=excluded.locked,
                  approved_at=excluded.approved_at
                """,
                (uuid.uuid4().hex, scene_id, candidate_id, int(locked), self._now()),
            )
            db.execute(
                "UPDATE media_candidates SET approved=(id=?), manually_selected=(id=?) WHERE scene_id=?",
                (candidate_id, candidate_id, scene_id),
            )
            return True

    def media_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM media_candidates WHERE id=?", (candidate_id,)).fetchone()
            return dict(row) if row else None

    def project_bundle(self, project_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            project = db.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
            if not project:
                return None
            article = db.execute("SELECT * FROM articles WHERE project_id=?", (project_id,)).fetchone()
            facts = [dict(row) for row in db.execute("SELECT * FROM facts WHERE project_id=? ORDER BY rowid", (project_id,))]
            script = [
                dict(row)
                for row in db.execute(
                    """
                    SELECT ss.* FROM script_sentences ss
                    JOIN script_versions sv ON sv.id=ss.script_version_id
                    WHERE ss.project_id=? AND sv.version=(
                      SELECT MAX(version) FROM script_versions WHERE project_id=?
                    ) ORDER BY ss.order_index
                    """,
                    (project_id, project_id),
                )
            ]
            scenes = [dict(row) for row in db.execute("SELECT * FROM scenes WHERE project_id=? ORDER BY order_index", (project_id,))]
            subtitles = [
                dict(row)
                for row in db.execute(
                    """
                    SELECT sc.* FROM subtitle_cues sc
                    JOIN scenes s ON s.id=sc.scene_id
                    WHERE s.project_id=? ORDER BY sc.start_time
                    """,
                    (project_id,),
                )
            ]
            media = [
                dict(row)
                for row in db.execute(
                    """
                    SELECT mc.*, CASE WHEN am.media_candidate_id=mc.id THEN 1 ELSE 0 END selected
                    FROM media_candidates mc
                    JOIN scenes s ON s.id=mc.scene_id
                    LEFT JOIN approved_media am ON am.scene_id=mc.scene_id
                    WHERE s.project_id=? ORDER BY s.order_index, mc.final_score DESC
                    """,
                    (project_id,),
                )
            ]
            voice_segments = [
                dict(row)
                for row in db.execute(
                    """
                    SELECT vs.* FROM voice_segments vs JOIN scenes s ON s.id=vs.scene_id
                    WHERE s.project_id=? ORDER BY s.order_index
                    """,
                    (project_id,),
                )
            ]
            return {
                "project": dict(project),
                "article": dict(article) if article else None,
                "facts": facts,
                "script": script,
                "scenes": scenes,
                "subtitles": subtitles,
                "media": media,
                "voice_segments": voice_segments,
            }
