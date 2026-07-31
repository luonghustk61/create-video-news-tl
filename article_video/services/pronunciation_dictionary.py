from __future__ import annotations

import json
from pathlib import Path

from article_video.config import PROJECT_ROOT
from article_video.database import Database


class PronunciationDictionary:
    def __init__(self, language: str, database: Database | None = None):
        self.language = "vi" if language.startswith("vi") else "en"
        self.database = database
        bundled = PROJECT_ROOT / "data" / f"pronunciation_{self.language}.json"
        self.entries = json.loads(bundled.read_text(encoding="utf-8")) if bundled.exists() else {}
        if database:
            self.entries.update(database.list_pronunciations(self.language))

    def apply(self, text: str) -> str:
        result = text
        for display in sorted(self.entries, key=len, reverse=True):
            result = result.replace(display, self.entries[display])
        return result

    def save(self, display_text: str, speech_text: str) -> None:
        display = display_text.strip()
        speech = speech_text.strip()
        if not display or not speech:
            raise ValueError("Cụm hiển thị và cách đọc không được để trống")
        self.entries[display] = speech
        if self.database:
            self.database.save_pronunciation(self.language, display, speech)
