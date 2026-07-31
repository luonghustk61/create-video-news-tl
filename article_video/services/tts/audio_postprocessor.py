from __future__ import annotations

import json
import subprocess
from pathlib import Path


def probe_audio(path: Path) -> dict:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration:stream=codec_type,sample_rate,channels",
            "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "ffprobe không đọc được audio")
    payload = json.loads(result.stdout)
    streams = payload.get("streams") or []
    if not any(item.get("codec_type") == "audio" for item in streams):
        raise RuntimeError("No audio was received: file không có audio stream")
    duration = float((payload.get("format") or {}).get("duration") or 0)
    if duration < 0.15:
        raise RuntimeError("No audio was received: audio rỗng hoặc quá ngắn")
    return {"duration": duration, "streams": streams}


def postprocess_audio(source: Path, destination: Path) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(source),
            "-af",
            "silenceremove=start_periods=1:start_silence=0.05:start_threshold=-48dB,"
            "areverse,"
            "silenceremove=start_periods=1:start_silence=0.12:start_threshold=-48dB,"
            "areverse,"
            "highpass=f=70,acompressor=threshold=-18dB:ratio=2.2:attack=8:release=90,"
            "loudnorm=I=-16:TP=-1.5:LRA=9,alimiter=limit=0.95",
            "-ar", "24000", "-ac", "1", "-c:a", "pcm_s16le", str(destination),
        ],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "FFmpeg audio post-process thất bại")
    return probe_audio(destination)
