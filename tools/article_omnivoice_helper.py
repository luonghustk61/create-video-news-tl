from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "")
    return text.strip()


def split_chunks(text: str, max_chars: int = 260) -> list[str]:
    sentences = re.split(r"(?<=[.!?;:])\s+", clean_text(text))
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        if len(sentence) > max_chars:
            words = sentence.split()
            for word in words:
                candidate = f"{current} {word}".strip()
                if len(candidate) > max_chars and current:
                    chunks.append(current)
                    current = word
                else:
                    current = candidate
            continue
        candidate = f"{current} {sentence}".strip()
        if len(candidate) > max_chars and current:
            chunks.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks or [clean_text(text)]


def write_voxcpm2(text: str, output: Path, segments: list[str] | None = None,
                  reference_audio: str | None = None) -> dict:
    from voxcpm import VoxCPM

    model = VoxCPM.from_pretrained(
        "openbmb/VoxCPM2",
        load_denoiser=False,
        optimize=False,
        device=os.environ.get("OMNIVOICE_VOXCPM_DEVICE", "cuda"),
    )
    sample_rate = 48000
    source_segments = [clean_text(item) for item in (segments or split_chunks(text)) if clean_text(item)]
    parts = []
    durations = []
    silence = np.zeros(int(sample_rate * 0.16), dtype=np.float32)
    generated_reference = None
    for index, chunk in enumerate(source_segments):
        wav = model.generate(
            text=chunk,
            reference_wav_path=reference_audio or generated_reference,
            cfg_value=float(os.environ.get("OMNIVOICE_VOXCPM_GUIDANCE", "2.0")),
            inference_timesteps=int(os.environ.get("OMNIVOICE_VOXCPM_STEPS", "8")),
        )
        wav = np.asarray(wav, dtype=np.float32).reshape(-1)
        durations.append(float(len(wav) / sample_rate + (0.16 if index < len(source_segments) - 1 else 0)))
        parts.append(wav)
        if index < len(source_segments) - 1:
            parts.append(silence)
        # Khi người dùng chưa nghe/chọn mẫu, lấy chính cảnh đầu làm mẫu cố định
        # cho các cảnh sau để tránh đổi người đọc giữa video.
        if index == 0 and not reference_audio and len(source_segments) > 1:
            handle = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
            handle.close()
            sf.write(handle.name, wav, sample_rate)
            generated_reference = handle.name
    audio = np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)
    sf.write(str(output), audio, sample_rate)
    if generated_reference:
        Path(generated_reference).unlink(missing_ok=True)
    return {"engine": "voxcpm2-direct", "segments": len(source_segments), "durations": durations}


def write_kittentts(text: str, output: Path, segments: list[str] | None = None) -> dict:
    from kittentts import KittenTTS

    model = KittenTTS(os.environ.get("OMNIVOICE_KITTENTTS_MODEL", "KittenML/kitten-tts-mini-0.8"))
    voice = os.environ.get("OMNIVOICE_UK_VOICE", "expr-voice-2-m")
    source_segments = [clean_text(item) for item in (segments or [text]) if clean_text(item)]
    parts = []
    durations = []
    silence = np.zeros(int(24000 * 0.14), dtype=np.float32)
    for index, item in enumerate(source_segments):
        wav = np.asarray(model.generate(item, voice=voice, speed=1.0), dtype=np.float32).reshape(-1)
        durations.append(float(len(wav) / 24000 + (0.14 if index < len(source_segments) - 1 else 0)))
        parts.append(wav)
        if index < len(source_segments) - 1:
            parts.append(silence)
    sf.write(str(output), np.concatenate(parts), 24000)
    return {"engine": "kittentts-direct", "voice": voice, "segments": len(source_segments), "durations": durations}


def main() -> int:
    payload = json.loads(sys.stdin.read())
    text = clean_text(payload.get("text", ""))
    output = Path(payload["output"])
    language = payload.get("language", "vi")
    segments = payload.get("segments") if isinstance(payload.get("segments"), list) else None
    reference_audio = payload.get("reference_audio") or None
    if not text:
        raise ValueError("No text to synthesize")
    output.parent.mkdir(parents=True, exist_ok=True)
    if language == "en":
        detail = write_kittentts(text, output, segments)
    else:
        detail = write_voxcpm2(text, output, segments, reference_audio)
    print(json.dumps(detail, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
