from __future__ import annotations

import sqlite3
from pathlib import Path

from article_video.config import load_config


BUILTIN_PRESETS = [
    {"id": "default", "name": "OmniVoice mặc định", "language": "multilingual", "type": "preset"},
]


class VoiceRegistry:
    def __init__(self, data_dir: Path | None = None):
        config = load_config()
        self.data_dir = data_dir or Path(
            config.get("omnivoice", {}).get("data_dir")
            or "D:/Business/AutoGenVid/OmniVoiceData"
        )

    def list_profiles(self) -> list[dict]:
        profiles = list(BUILTIN_PRESETS)
        database = self.data_dir / "omnivoice.db"
        if not database.exists():
            return profiles
        connection = sqlite3.connect(database)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(
                "SELECT id, name, language, ref_audio_path, is_demo, verified_own_voice "
                "FROM voice_profiles ORDER BY is_demo, name"
            )
            profiles.extend(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "language": row["language"] or "multilingual",
                    "type": "profile",
                    "has_reference": bool(row["ref_audio_path"]),
                    "is_demo": bool(row["is_demo"]),
                    "verified_own_voice": bool(row["verified_own_voice"]),
                }
                for row in rows
            )
        finally:
            connection.close()
        return profiles

    def presets(self) -> dict[str, dict]:
        return {
            "vi_female_news": {"voice_id": "default", "language": "vi", "seed": 3101},
            "vi_male_news": {"voice_id": "default", "language": "vi", "seed": 3102},
            "en_gb_female_news": {"voice_id": "default", "language": "en-GB", "seed": 4101},
            "en_gb_male_news": {"voice_id": "default", "language": "en-GB", "seed": 4102},
        }
