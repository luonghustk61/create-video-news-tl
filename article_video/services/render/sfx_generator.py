from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path


def _write(path: Path, samples: list[float], rate: int = 24000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(
            b"".join(struct.pack("<h", max(-32768, min(32767, int(value * 32767)))) for value in samples)
        )
    return path


def generate_sfx(directory: Path) -> dict[str, Path]:
    rate = 24000
    rng = random.Random(20260731)
    swoosh = []
    for index in range(round(rate * 0.42)):
        t = index / rate
        envelope = math.sin(math.pi * t / 0.42) ** 2
        tone = math.sin(2 * math.pi * (180 + 1500 * t) * t)
        swoosh.append((0.12 * tone + 0.07 * rng.uniform(-1, 1)) * envelope)
    ting = []
    for index in range(round(rate * 0.55)):
        t = index / rate
        envelope = math.exp(-7 * t)
        ting.append(0.18 * envelope * (math.sin(2 * math.pi * 1150 * t) + 0.4 * math.sin(2 * math.pi * 2300 * t)))
    pop = []
    for index in range(round(rate * 0.22)):
        t = index / rate
        envelope = math.exp(-18 * t)
        pop.append(
            0.24 * envelope
            * (math.sin(2 * math.pi * 180 * t) + 0.35 * math.sin(2 * math.pi * 760 * t))
        )
    return {
        "swoosh": _write(directory / "swoosh.wav", swoosh),
        "ting": _write(directory / "ting.wav", ting),
        "pop": _write(directory / "pop.wav", pop),
    }
