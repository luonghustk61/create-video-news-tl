from __future__ import annotations

import json
import subprocess
import uuid
from pathlib import Path
from typing import Callable

from .motion_card_renderer import render_motion_card, render_sticker_asset
from .render_validator import validate_render
from .sfx_generator import generate_sfx
from .timeline_builder import TimelineScene


def _subtitle_path(path: Path) -> str:
    value = path.resolve().as_posix().replace(":", r"\:")
    return value.replace("'", r"\'")


class FFmpegRenderer:
    def __init__(self, width: int = 1080, height: int = 1920, fps: int = 30):
        self.width = width
        self.height = height
        self.fps = fps
        probe = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.encoder = "h264_nvenc" if "h264_nvenc" in probe.stdout else "libx264"

    def _video_args(self) -> list[str]:
        if self.encoder == "h264_nvenc":
            return ["-c:v", "h264_nvenc", "-preset", "p4", "-tune", "hq", "-cq", "21", "-b:v", "0"]
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "20"]

    @staticmethod
    def _run(command: list[str], log_path: Path) -> None:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=900,
            check=False,
        )
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            "COMMAND\n" + json.dumps(command, ensure_ascii=False, indent=2)
            + "\n\nSTDOUT\n" + result.stdout + "\n\nSTDERR\n" + result.stderr,
            encoding="utf-8",
        )
        if result.returncode:
            raise RuntimeError(
                f"FFmpeg thất bại ({result.returncode}); xem log {log_path}: {result.stderr[-500:]}"
            )

    def _render_scene(
        self,
        scene: TimelineScene,
        index: int,
        work_dir: Path,
        sfx: dict[str, Path],
    ) -> tuple[Path, list[str]]:
        if not scene.media_path.exists():
            raise FileNotFoundError(f"Thiếu media: {scene.media_path}")
        if not scene.audio_path.exists():
            raise FileNotFoundError(f"Thiếu voice: {scene.audio_path}")
        motion_card = render_motion_card(
            scene.media_path,
            scene.media_type,
            scene.overlay_label,
            scene.overlay_headline,
            scene.caption,
            scene.entity,
            work_dir / "motion_cards" / f"{index:03d}.jpg",
            variant=index,
            width=self.width,
            height=self.height,
            show_sticker=False,
        )
        sticker = render_sticker_asset(
            work_dir / "stickers" / f"{index:03d}.png",
            variant=index,
        )
        output = work_dir / "segments" / f"{index:03d}.mp4"
        output.parent.mkdir(parents=True, exist_ok=True)
        duration = max(0.3, scene.duration)
        command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
        command.extend(
            ["-loop", "1", "-framerate", str(self.fps), "-t", f"{duration:.3f}", "-i", str(motion_card)]
        )
        zoom_step = (0.00018, 0.00024, 0.00015, 0.00028)[index % 4]
        pan_x = "iw/2-(iw/zoom/2)" if index % 2 == 0 else "iw/2-(iw/zoom/2)+8*sin(on/24)"
        visual = (
            f"[0:v]zoompan=z='min(zoom+{zoom_step},1.035)':"
            f"x='{pan_x}':y='ih/2-(ih/zoom/2)':"
            f"d=1:s={self.width}x{self.height}:fps={self.fps},"
            f"fade=t=in:st=0:d=0.16:color={'0x6b4d00' if index % 4 == 3 else 'black'},"
            f"fade=t=out:st={max(0, duration - 0.16):.3f}:d=0.16[base]"
        )
        command.extend(
            [
                "-i", str(scene.audio_path),
                "-loop", "1", "-i", str(sticker),
                "-i", str(sfx["swoosh"]),
                "-i", str(sfx["ting" if index % 2 == 0 else "pop"]),
            ]
        )
        filters = (
            visual
            + ";[base][2:v]overlay="
            + "x='W-w-48':y='1080+18*sin((t-0.36)*14)*exp(-max(t-0.36,0)*4)'"
            + ":enable='gte(t,0.36)':format=auto[v];"
            + f"[1:a]apad=pad_dur={duration:.3f},atrim=0:{duration:.3f},asetpts=N/SR/TB[voice];"
            + "[3:a]volume=0.24,adelay=25|25[whoosh];"
            + "[4:a]volume=0.19,adelay=390|390[pop];"
            + "[voice][whoosh][pop]amix=inputs=3:duration=first:dropout_transition=0,"
            + f"atrim=0:{duration:.3f}[a]"
        )
        command.extend(
            [
                "-filter_complex", filters, "-map", "[v]", "-map", "[a]",
                *self._video_args(),
                "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
                "-r", str(self.fps), "-pix_fmt", "yuv420p", "-t", f"{duration:.3f}",
                "-movflags", "+faststart", str(output),
            ]
        )
        self._run(command, work_dir / "logs" / f"scene-{index:03d}.log")
        return output, command

    def render(
        self,
        timeline: list[TimelineScene],
        ass_path: Path,
        output_path: Path,
        work_dir: Path,
        progress: Callable[[int, str], None] | None = None,
    ) -> dict:
        work_dir.mkdir(parents=True, exist_ok=True)
        sfx = generate_sfx(work_dir / "sfx")
        segments: list[Path] = []
        commands: list[list[str]] = []
        for index, scene in enumerate(timeline):
            if progress:
                progress(round(index * 75 / len(timeline)), f"Render cảnh {index + 1}/{len(timeline)}")
            segment, command = self._render_scene(scene, index, work_dir, sfx)
            segments.append(segment)
            commands.append(command)
        concat_file = work_dir / "concat.txt"
        concat_file.write_text(
            "\n".join(f"file '{path.resolve().as_posix().replace(chr(39), chr(39) * 2)}'" for path in segments),
            encoding="utf-8",
        )
        partial = output_path.with_suffix(".partial.mp4")
        partial.parent.mkdir(parents=True, exist_ok=True)
        subtitle_filter = f"subtitles='{_subtitle_path(ass_path)}'"
        final_command = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-vf", subtitle_filter,
            *self._video_args(),
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
            "-r", str(self.fps), "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(partial),
        ]
        if progress:
            progress(80, "Ghép cảnh và burn subtitle")
        self._run(final_command, work_dir / "logs" / "final.log")
        commands.append(final_command)
        validation = validate_render(partial, self.width, self.height)
        partial.replace(output_path)
        if progress:
            progress(100, "Render hoàn tất và đã kiểm tra")
        return {
            "output_path": str(output_path),
            "encoder": self.encoder,
            "validation": validation,
            "commands": commands,
        }
