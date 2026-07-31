from __future__ import annotations

import math
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps


YELLOW = "#ffd23f"
CREAM = "#fff7df"
RED = "#ff4057"
CYAN = "#4ed8d8"
INK = "#080b0f"


def _font(size: int, bold: bool = True):
    names = ("arialbd.ttf", "segoeuib.ttf") if bold else ("arial.ttf", "segoeui.ttf")
    for name in names:
        path = Path("C:/Windows/Fonts") / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def _fit_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    width: int,
    max_lines: int,
    start_size: int,
    minimum_size: int,
) -> tuple[list[str], ImageFont.FreeTypeFont]:
    value = " ".join(text.upper().split())
    for size in range(start_size, minimum_size - 1, -2):
        font = _font(size)
        words = value.split()
        lines: list[str] = []
        current = ""
        for word in words:
            proposed = f"{current} {word}".strip()
            if draw.textlength(proposed, font=font) <= width:
                current = proposed
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        if len(lines) <= max_lines:
            return lines, font
    return lines[:max_lines], _font(minimum_size)


def _rounded_mask(size: tuple[int, int], radius: int) -> Image.Image:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255
    )
    return mask


def _video_poster(path: Path, output: Path) -> Path | None:
    output.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", "0.25", "-i", str(path), "-frames:v", "1", str(output),
        ],
        capture_output=True,
        timeout=45,
        check=False,
    )
    return output if result.returncode == 0 and output.exists() else None


def _fallback_photo(size: tuple[int, int], headline: str) -> Image.Image:
    image = Image.new("RGB", size, "#132638")
    draw = ImageDraw.Draw(image)
    for x in range(-size[1], size[0], 72):
        draw.polygon(
            [(x, 0), (x + 38, 0), (x + size[1] + 38, size[1]), (x + size[1], size[1])],
            fill="#1f5274" if (x // 72) % 2 else "#183e5a",
        )
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse(
        (int(size[0] * .18), int(size[1] * .18), int(size[0] * .82), int(size[1] * .82)),
        fill=(255, 210, 63, 55),
    )
    image = Image.alpha_composite(image.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(45)))
    draw = ImageDraw.Draw(image)
    initials = "".join(word[0] for word in headline.split()[:3]).upper() or "NEWS"
    font = _font(min(size) // 5)
    draw.text(
        (size[0] // 2, size[1] // 2),
        initials,
        font=font,
        anchor="mm",
        fill=YELLOW,
        stroke_width=5,
        stroke_fill=INK,
    )
    return image.convert("RGB")


def _open_media(
    media_path: Path,
    media_type: str,
    headline: str,
    size: tuple[int, int],
    scratch: Path,
) -> Image.Image:
    source_path = media_path
    if media_type == "video":
        source_path = _video_poster(media_path, scratch) or media_path
    if media_type != "graphic":
        try:
            with Image.open(source_path) as source:
                return source.convert("RGB")
        except (OSError, ValueError):
            pass
    return _fallback_photo(size, headline)


def _photo_card(
    source: Image.Image,
    size: tuple[int, int],
    rotation: float,
    accent: str,
) -> Image.Image:
    border = 12
    radius = 30
    card = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle(
        (0, 0, size[0] - 1, size[1] - 1),
        radius=radius,
        fill="#faf9f3",
        outline=accent,
        width=4,
    )
    inner = (size[0] - 2 * border, size[1] - 2 * border)
    source_ratio = source.width / max(1, source.height)
    target_ratio = inner[0] / max(1, inner[1])
    if abs(source_ratio - target_ratio) > 0.55:
        photo = ImageOps.fit(
            source, inner, Image.Resampling.LANCZOS, centering=(0.5, 0.42)
        ).filter(ImageFilter.GaussianBlur(24))
        contained = ImageOps.contain(source, inner, Image.Resampling.LANCZOS)
        photo.paste(
            contained,
            ((inner[0] - contained.width) // 2, (inner[1] - contained.height) // 2),
        )
    else:
        photo = ImageOps.fit(
            source, inner, Image.Resampling.LANCZOS, centering=(0.5, 0.35)
        )
    card.paste(photo.convert("RGBA"), (border, border), _rounded_mask(inner, radius - border))
    return card.rotate(rotation, expand=True, resample=Image.Resampling.BICUBIC)


def _paste_glow(base: Image.Image, item: Image.Image, center: tuple[int, int], color: str) -> None:
    x = int(center[0] - item.width / 2)
    y = int(center[1] - item.height / 2)
    alpha = item.getchannel("A")
    shadow = Image.new("RGBA", item.size, (0, 0, 0, 0))
    shadow.putalpha(alpha.filter(ImageFilter.GaussianBlur(22)))
    tint = Image.new("RGBA", item.size, color)
    tint.putalpha(alpha.filter(ImageFilter.GaussianBlur(18)).point(lambda value: value // 2))
    base.alpha_composite(shadow, (x + 8, y + 25))
    base.alpha_composite(tint, (x, y))
    base.alpha_composite(item, (x, y))


def _label(text: str, fill: str, angle: float = 0) -> Image.Image:
    value = " ".join(text.upper().split())[:22]
    font = _font(42)
    probe = Image.new("RGB", (1, 1))
    draw = ImageDraw.Draw(probe)
    bbox = draw.textbbox((0, 0), value, font=font)
    width = bbox[2] - bbox[0] + 54
    height = bbox[3] - bbox[1] + 32
    image = Image.new("RGBA", (width + 22, height + 22), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (9, 9, width + 12, height + 12),
        radius=10,
        fill=fill,
        outline="#090b0f",
        width=5,
    )
    draw.text(
        ((width + 22) // 2, (height + 22) // 2 + 2),
        value,
        font=font,
        anchor="mm",
        fill="#090b0f",
    )
    return image.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)


def _sticker(variant: int, size: int = 170) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    center = size // 2
    points = []
    for index in range(20):
        angle = math.pi * index / 10 - math.pi / 2
        radius = size * (.47 if index % 2 == 0 else .34)
        points.append((center + math.cos(angle) * radius, center + math.sin(angle) * radius))
    draw.polygon(points, fill=[RED, YELLOW, "#8b5cf6", CYAN][variant % 4], outline="#ffffff")
    icon = ["!", "★", "?", "⚡"][variant % 4]
    draw.text(
        (center, center + 3),
        icon,
        font=_font(82),
        anchor="mm",
        fill="#ffffff",
        stroke_width=5,
        stroke_fill=INK,
    )
    return image


def _background(width: int, height: int, variant: int) -> Image.Image:
    image = Image.new("RGBA", (width, height), INK)
    draw = ImageDraw.Draw(image)
    step = 44
    for x in range(0, width + 1, step):
        draw.line((x, 0, x, height), fill="#20252c", width=1)
    for y in range(0, height + 1, step):
        draw.line((0, y, width, y), fill="#20252c", width=1)
    for x in range(0, width + 1, step * 4):
        draw.line((x, 0, x, height), fill="#2a3139", width=2)
    for y in range(0, height + 1, step * 4):
        draw.line((0, y, width, y), fill="#2a3139", width=2)
    if variant % 4 == 3:
        glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse(
            (-180, 500, width + 180, height + 500),
            fill=(255, 200, 35, 80),
        )
        image = Image.alpha_composite(image, glow.filter(ImageFilter.GaussianBlur(120)))
    return image


def render_motion_card(
    media_path: Path,
    media_type: str,
    label: str,
    headline: str,
    caption: str,
    entity: str,
    output: Path,
    variant: int = 0,
    width: int = 1080,
    height: int = 1920,
    show_sticker: bool = True,
) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    base = _background(width, height, variant)
    draw = ImageDraw.Draw(base)

    lines, title_font = _fit_lines(draw, headline, width - 120, 2, 78, 46)
    line_height = int(title_font.size * 1.02)
    title_y = 62
    title_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    title_draw = ImageDraw.Draw(title_layer)
    title_color = YELLOW if variant % 3 != 1 else CREAM
    for index, line in enumerate(lines):
        x = width // 2
        y = title_y + index * line_height
        title_draw.text(
            (x + 6, y + 10),
            line,
            font=title_font,
            anchor="mt",
            fill="#000000",
            stroke_width=6,
            stroke_fill="#000000",
        )
        title_draw.text(
            (x, y),
            line,
            font=title_font,
            anchor="mt",
            fill=title_color,
            stroke_width=3,
            stroke_fill="#4b3610",
        )
    glow = title_layer.filter(ImageFilter.GaussianBlur(16))
    base.alpha_composite(glow)
    base.alpha_composite(title_layer)

    card_size = [(900, 1040), (920, 990), (880, 1060), (930, 970), (860, 990)][variant % 5]
    source = _open_media(
        media_path,
        media_type,
        headline,
        (card_size[0] - 24, card_size[1] - 24),
        output.with_suffix(".poster.png"),
    )
    rotation = [-2.2, 1.8, -1.2, 1.2, -2.8][variant % 5]
    accent = [CYAN, "#ffffff", RED, YELLOW, "#ffffff"][variant % 5]
    card = _photo_card(source, card_size, rotation, accent)
    card_center_y = 780 if len(lines) == 1 else 815
    _paste_glow(base, card, (width // 2, card_center_y), accent)

    number = re.search(
        r"\b\d+(?:[.,]\d+)?\s*(?:tuổi|triệu|tỷ|%|phút|bàn|trận|million|years?)?\b",
        f"{headline} {caption}",
        re.I,
    )
    left_text = number.group(0) if number else (label or "TIN NÓNG")
    right_text = entity if entity and entity.lower() != left_text.lower() else "ĐÁNG CHÚ Ý"
    left = _label(left_text, YELLOW, -3.5)
    right = _label(right_text, CREAM if variant % 2 else RED, 3.5)
    base.alpha_composite(left, (62, 1230))
    base.alpha_composite(right, (width - right.width - 62, 1260))
    if show_sticker:
        sticker = _sticker(variant)
        base.alpha_composite(sticker.rotate(6, expand=True), (width - 235, 1080))

    if variant % 5 == 4:
        thumb_size = (245, 210)
        for index, x in enumerate((130, 415, 700)):
            thumb_source = ImageOps.fit(
                source,
                (thumb_size[0] - 18, thumb_size[1] - 18),
                Image.Resampling.LANCZOS,
                centering=(.25 + index * .25, .4),
            )
            thumb = _photo_card(thumb_source, thumb_size, -4 + index * 4, "#ffffff")
            base.alpha_composite(thumb, (x, 1325))

    output_image = base.convert("RGB")
    output_image.save(output, quality=94)
    output.with_suffix(".poster.png").unlink(missing_ok=True)
    return output


def render_sticker_asset(output: Path, variant: int = 0) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    _sticker(variant).rotate(6, expand=True).save(output)
    return output
