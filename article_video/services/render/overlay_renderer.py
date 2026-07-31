from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _font(size: int, bold: bool = False):
    filename = "arialbd.ttf" if bold else "arial.ttf"
    path = Path("C:/Windows/Fonts") / filename
    return ImageFont.truetype(str(path), size) if path.exists() else ImageFont.load_default()


def _fit(draw, text: str, font, width: int) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_overlay(label: str, headline: str, output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    if not label and not headline:
        image.save(output)
        return output
    draw = ImageDraw.Draw(image)
    label_font = _font(34, True)
    title_font = _font(58, True)
    draw.rounded_rectangle((58, 74, 455, 145), 18, fill=(255, 209, 59, 245))
    draw.text((84, 90), label[:22], font=label_font, fill=(12, 17, 22, 255))
    lines = _fit(draw, headline.upper(), title_font, 900)[:3]
    box_height = 48 + len(lines) * 74
    draw.rounded_rectangle((55, 170, 1025, 170 + box_height), 20, fill=(10, 15, 20, 205))
    for index, line in enumerate(lines):
        draw.text((86, 194 + index * 74), line, font=title_font, fill=(247, 243, 232, 255))
    image.save(output)
    return output
