from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image


ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}


def validate_upload(path: Path, maximum_bytes: int = 50 * 1024 * 1024) -> str:
    if not path.exists() or path.stat().st_size <= 0:
        raise ValueError("File upload rỗng")
    if path.stat().st_size > maximum_bytes:
        raise ValueError("File upload vượt quá giới hạn dung lượng")
    suffix = path.suffix.lower()
    if suffix in ALLOWED_IMAGE_EXTENSIONS:
        try:
            with Image.open(path) as image:
                image.verify()
        except Exception as exc:
            raise ValueError("File không phải ảnh hợp lệ") from exc
        return "image"
    if suffix in ALLOWED_VIDEO_EXTENSIONS:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if result.returncode != 0 or "video" not in result.stdout:
            raise ValueError("File không phải video hợp lệ")
        return "video"
    raise ValueError("Chỉ chấp nhận JPG, PNG, WebP, MP4, MOV hoặc WebM")
