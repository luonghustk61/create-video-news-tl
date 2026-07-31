from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from article_video.services.tts.omnivoice_service import OmniVoiceService


def main() -> int:
    output_dir = ROOT / ".work" / "omnivoice-smoke"
    output_dir.mkdir(parents=True, exist_ok=True)
    service = OmniVoiceService()
    results = {
        "health": service.ensure_backend(timeout=120),
        "vi": service.synthesize(
            "Newcastle United đang chuẩn bị cho mùa giải mới.",
            output_dir / "vi.wav",
            "default",
            "vi",
            3101,
        ),
        "en": service.synthesize(
            "Newcastle United are preparing for the new season.",
            output_dir / "en.wav",
            "29080d18",
            "en",
            4101,
        ),
    }
    (output_dir / "result.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(results, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
