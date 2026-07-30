from __future__ import annotations

import json
import os
import re
import sys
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


def write_voxcpm2(text: str, output: Path) -> str:
    from voxcpm import VoxCPM

    model = VoxCPM.from_pretrained(
        "openbmb/VoxCPM2",
        load_denoiser=False,
        optimize=False,
        device=os.environ.get("OMNIVOICE_VOXCPM_DEVICE", "cuda"),
    )
    sample_rate = 48000
    parts = []
    silence = np.zeros(int(sample_rate * 0.16), dtype=np.float32)
    for chunk in split_chunks(text):
        wav = model.generate(
            text=chunk,
            cfg_value=float(os.environ.get("OMNIVOICE_VOXCPM_GUIDANCE", "2.0")),
            inference_timesteps=int(os.environ.get("OMNIVOICE_VOXCPM_STEPS", "8")),
        )
        wav = np.asarray(wav, dtype=np.float32).reshape(-1)
        parts.append(wav)
        parts.append(silence)
    audio = np.concatenate(parts) if parts else np.zeros(1, dtype=np.float32)
    sf.write(str(output), audio, sample_rate)
    return f"voxcpm2-direct chunks={max(1, len(parts) // 2)}"


def write_kittentts(text: str, output: Path) -> str:
    from kittentts import KittenTTS

    model = KittenTTS(os.environ.get("OMNIVOICE_KITTENTTS_MODEL", "KittenML/kitten-tts-mini-0.8"))
    voice = os.environ.get("OMNIVOICE_UK_VOICE", "expr-voice-2-m")
    wav = model.generate(text, voice=voice, speed=1.0)
    wav = np.asarray(wav, dtype=np.float32).reshape(-1)
    sf.write(str(output), wav, 24000)
    return f"kittentts-direct voice={voice}"


def main() -> int:
    payload = json.loads(sys.stdin.read())
    text = clean_text(payload.get("text", ""))
    output = Path(payload["output"])
    language = payload.get("language", "vi")
    if not text:
        raise ValueError("No text to synthesize")
    output.parent.mkdir(parents=True, exist_ok=True)
    if language == "en":
        detail = write_kittentts(text, output)
    else:
        detail = write_voxcpm2(text, output)
    print(detail)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
