from __future__ import annotations

import json
import subprocess
from pathlib import Path


def validate_render(path: Path, expected_width: int = 1080, expected_height: int = 1920) -> dict:
    if not path.exists() or path.stat().st_size < 4096:
        raise RuntimeError("Video đầu ra không tồn tại hoặc quá nhỏ")
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration:stream=index,codec_type,codec_name,width,height",
            "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "ffprobe thất bại")
    payload = json.loads(result.stdout)
    video = next((item for item in payload["streams"] if item["codec_type"] == "video"), None)
    audio = next((item for item in payload["streams"] if item["codec_type"] == "audio"), None)
    duration = float(payload.get("format", {}).get("duration") or 0)
    errors = []
    if not video:
        errors.append("thiếu video stream")
    if not audio:
        errors.append("thiếu audio stream")
    if video and (video.get("width"), video.get("height")) != (expected_width, expected_height):
        errors.append("sai độ phân giải")
    if duration <= 0.2:
        errors.append("duration không hợp lệ")
    if errors:
        raise RuntimeError("Render validation: " + ", ".join(errors))
    return {"duration": duration, "video": video, "audio": audio, "size": path.stat().st_size}
