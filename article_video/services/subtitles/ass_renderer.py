from __future__ import annotations

from pathlib import Path


def _time(seconds: float) -> str:
    centiseconds = max(0, round(seconds * 100))
    hours, remainder = divmod(centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000)
    secs, cs = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def _escape(text: str) -> str:
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", r"\N")


def render_ass(cues: list[dict], output_path: Path, width: int = 1080, height: int = 1920) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: News,Arial,54,&H00FFFFFF,&H0000D7FF,&H00101820,&H90000000,-1,0,0,0,100,100,0,0,1,4,1,2,70,70,170,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [
        f"Dialogue: 0,{_time(cue['start_time'])},{_time(cue['end_time'])},News,,0,0,0,,{_escape(cue['text'])}"
        for cue in cues
        if cue["end_time"] > cue["start_time"]
    ]
    output_path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8-sig")
    return output_path
