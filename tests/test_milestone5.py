import math
import struct
import wave

from PIL import Image

from article_video.services.render.ffmpeg_renderer import FFmpegRenderer
from article_video.services.render.render_validator import validate_render
from article_video.services.render.timeline_builder import TimelineScene
from article_video.services.subtitles.ass_renderer import render_ass


def make_tone(path, seconds=0.7, rate=24000):
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        frames = [
            struct.pack("<h", int(7000 * math.sin(2 * math.pi * 330 * index / rate)))
            for index in range(round(seconds * rate))
        ]
        output.writeframes(b"".join(frames))


def test_ffmpeg_gpu_smoke_render(tmp_path):
    media = tmp_path / "media.png"
    Image.new("RGB", (1080, 1920), "#193143").save(media)
    audio = tmp_path / "voice.wav"
    make_tone(audio)
    ass = render_ass(
        [{"start_time": 0, "end_time": 0.7, "text": "Bản tin thử nghiệm"}],
        tmp_path / "subtitles.ass",
    )
    timeline = [
        TimelineScene(
            scene_id="scene-1",
            order_index=0,
            duration=0.7,
            media_path=media,
            media_type="graphic",
            audio_path=audio,
            overlay_label="TIN BÓNG ĐÁ",
            overlay_headline="RENDER GPU",
        )
    ]
    output = tmp_path / "smoke.mp4"
    result = FFmpegRenderer().render(timeline, ass, output, tmp_path / "work")
    validation = validate_render(output)
    assert result["encoder"] in {"h264_nvenc", "libx264"}
    assert validation["video"]["width"] == 1080
    assert validation["audio"]["codec_type"] == "audio"
