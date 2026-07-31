from __future__ import annotations

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from article_video.schemas import Fact, ScenePlan


def _font(size: int, bold: bool = False):
    candidates = [
        Path("C:/Windows/Fonts") / ("arialbd.ttf" if bold else "arial.ttf"),
        Path("C:/Windows/Fonts") / ("segoeuib.ttf" if bold else "segoeui.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_fact_card(
    scene: ScenePlan,
    facts: list[Fact],
    output_path: Path,
    language: str = "vi",
    template: str = "headline_card",
) -> Path:
    linked = [fact for fact in facts if fact.id in scene.fact_ids]
    if not linked:
        raise ValueError("Graphic fallback requires at least one linked fact")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (1080, 1920), "#0b1015")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 1080, 28), fill="#ffd13b")
    draw.ellipse((720, 80, 1180, 540), fill="#182631")
    draw.ellipse((-240, 1330, 480, 2050), fill="#17212a")
    label_font = _font(42, True)
    title_font = _font(86, True)
    body_font = _font(48)
    source_font = _font(34)
    draw.rounded_rectangle((80, 175, 560, 255), 22, fill="#ffd13b")
    draw.text((112, 192), scene.overlay_label or "FOOTBALL NEWS", font=label_font, fill="#11161b")
    title = scene.overlay_headline or linked[0].claim
    y = 390
    for line in _wrap(draw, title.upper(), title_font, 900)[:5]:
        draw.text((80, y), line, font=title_font, fill="#f7f3e8")
        y += 106
    y += 85
    for line in _wrap(draw, linked[0].claim, body_font, 900)[:7]:
        draw.text((80, y), line, font=body_font, fill="#c8d2dc")
        y += 68
    source = linked[0].source_name or linked[0].source_url
    draw.line((80, 1680, 1000, 1680), fill="#33414d", width=3)
    draw.text((80, 1725), "NGUỒN / SOURCE", font=source_font, fill="#ffd13b")
    draw.text((80, 1780), source[:65], font=source_font, fill="#f7f3e8")
    draw.text((80, 1840), "GRAPHIC MINH HỌA — KHÔNG PHẢI ẢNH CHÍNH THỨC", font=_font(24), fill="#81909d")
    image.save(output_path, format="PNG", optimize=True)
    return output_path
