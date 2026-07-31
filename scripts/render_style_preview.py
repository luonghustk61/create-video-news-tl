from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from article_video.services.render.ffmpeg_renderer import FFmpegRenderer
from article_video.services.render.timeline_builder import TimelineScene
from article_video.services.subtitles.ass_renderer import render_ass


def extract_audio(source: Path, output: Path, start: float, duration: float) -> Path:
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", str(start), "-i", str(source), "-t", str(duration),
            "-vn", "-ar", "24000", "-ac", "1", str(output),
        ],
        check=True,
    )
    return output


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--media-one", type=Path, required=True)
    parser.add_argument("--media-two", type=Path, required=True)
    parser.add_argument("--audio-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    root = args.output.parent / f"{args.output.stem}-work"
    root.mkdir(parents=True, exist_ok=True)
    audio_one = extract_audio(args.audio_source, root / "voice-one.wav", 0, 5)
    audio_two = extract_audio(args.audio_source, root / "voice-two.wav", 5, 5)
    cues = [
        {"start_time": 0, "end_time": 2.5, "text": "Declan Rice là điểm tựa của Arsenal"},
        {"start_time": 2.5, "end_time": 5, "text": "ở trận chung kết Champions League"},
        {"start_time": 5, "end_time": 7.5, "text": "Kvaratskhelia là thử thách cực lớn"},
        {"start_time": 7.5, "end_time": 10, "text": "cho hàng phòng ngự Pháo thủ"},
    ]
    ass_path = render_ass(cues, root / "subtitles.ass")
    timeline = [
        TimelineScene(
            scene_id="style-one",
            order_index=0,
            duration=5,
            media_path=args.media_one,
            media_type="image",
            audio_path=audio_one,
            overlay_label="TIN BÓNG ĐÁ",
            overlay_headline="RICE — ĐIỂM TỰA ARSENAL",
            caption=cues[0]["text"],
            entity="DECLAN RICE",
        ),
        TimelineScene(
            scene_id="style-two",
            order_index=1,
            duration=5,
            media_path=args.media_two,
            media_type="image",
            audio_path=audio_two,
            overlay_label="ĐẠI CHIẾN CÚP C1",
            overlay_headline="AI SẼ KHÓA KVARATSKHELIA?",
            caption=cues[2]["text"],
            entity="KVARATSKHELIA",
        ),
    ]
    result = FFmpegRenderer().render(timeline, ass_path, args.output, root / "render")
    print(result["output_path"])
    print(result["encoder"])
    print(result["validation"])


if __name__ == "__main__":
    main()
