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
Style: News,Arial,58,&H00FFFFFF,&H00FFFFFF,&H00000000,&H50000000,-1,0,0,0,100,100,0,0,3,5,0,2,72,72,270,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: list[str] = []
    for cue in cues:
        start = float(cue["start_time"])
        end = float(cue["end_time"])
        words = str(cue["text"]).split()
        if end <= start or not words:
            continue
        lines.append(f"; Original: {_escape(str(cue['text']))}")
        word_duration = (end - start) / len(words)
        for index in range(len(words)):
            highlighted = []
            for word_index, word in enumerate(words):
                escaped = _escape(word)
                if word_index == index:
                    escaped = r"{\c&H001C9FFF&}" + escaped + r"{\c&H00FFFFFF&}"
                highlighted.append(escaped)
            event_start = start + index * word_duration
            event_end = start + (index + 1) * word_duration
            lines.append(
                f"Dialogue: 0,{_time(event_start)},{_time(event_end)},News,,0,0,0,,"
                + " ".join(highlighted)
            )
    output_path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8-sig")
    return output_path
