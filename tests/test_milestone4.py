import math
import struct
import wave

from article_video.services.subtitles.ass_renderer import render_ass
from article_video.services.tts.audio_postprocessor import postprocess_audio, probe_audio
from article_video.services.tts.omnivoice_service import OmniVoiceService
from article_video.services.tts.voice_registry import VoiceRegistry


def tone(path, seconds=0.45, rate=24000):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        for index in range(round(seconds * rate)):
            sample = int(9000 * math.sin(2 * math.pi * 440 * index / rate))
            output.writeframesraw(struct.pack("<h", sample))


def test_audio_probe_and_postprocess(tmp_path):
    raw = tmp_path / "raw.wav"
    processed = tmp_path / "processed.wav"
    tone(raw)
    assert probe_audio(raw)["duration"] >= 0.4
    result = postprocess_audio(raw, processed)
    assert result["duration"] > 0.2
    assert processed.exists()


def test_ass_generation_uses_real_timeline(tmp_path):
    output = render_ass(
        [
            {"start_time": 0.0, "end_time": 1.25, "text": "Xin chào"},
            {"start_time": 1.25, "end_time": 2.5, "text": "Newcastle United"},
        ],
        tmp_path / "subtitles.ass",
    )
    content = output.read_text(encoding="utf-8-sig")
    assert "0:00:01.25" in content
    assert "Newcastle United" in content
    assert "Style: News" in content


def test_audio_postprocess_keeps_internal_silence(tmp_path):
    source = tmp_path / "speech-with-pause.wav"
    rate = 24000
    samples = []
    for index in range(rate // 2):
        samples.append(int(7000 * math.sin(2 * math.pi * 330 * index / rate)))
    samples.extend([0] * (rate // 2))
    for index in range(rate // 2):
        samples.append(int(7000 * math.sin(2 * math.pi * 440 * index / rate)))
    with wave.open(str(source), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(b"".join(struct.pack("<h", sample) for sample in samples))
    result = postprocess_audio(source, tmp_path / "processed.wav")
    assert result["duration"] > 1.35


def test_voice_registry_and_omnivoice_health_are_safe():
    voices = VoiceRegistry().list_profiles()
    assert any(item["id"] == "default" for item in voices)
    health = OmniVoiceService().health()
    assert "ok" in health
