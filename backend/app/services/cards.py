import hashlib
from typing import List, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

CARD_BG = (24, 22, 18)
CARD_INK = (226, 214, 190)
CARD_DIM = (150, 140, 122)
PAGE_BG = (250, 248, 243)
PAGE_INK = (38, 36, 32)
Color = Tuple[int, int, int]


def font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size)
    except (TypeError, OSError):
        return ImageFont.load_default()


def tint(key: str) -> Color:
    digest = hashlib.sha1(key.encode("utf-8")).digest()
    hue = digest[0] / 255.0
    sat, val = 0.45, 0.78
    i = int(hue * 6) % 6
    f = hue * 6 - int(hue * 6)
    p, q, t = val * (1 - sat), val * (1 - f * sat), val * (1 - (1 - f) * sat)
    rgb = [(val, t, p), (q, val, p), (p, val, t), (p, q, val), (t, p, val), (val, p, q)][i]
    return tuple(int(c * 255) for c in rgb)  # type: ignore[return-value]


def monogram(name: str) -> str:
    rest = name[4:] if name.lower().startswith("form") and len(name) > 4 else name
    rest = rest.lstrip(".")
    letters = [c for c in rest if c.isalnum()]
    if not letters:
        return "F"
    caps = [c for c in rest if c.isupper()]
    if len(caps) >= 2:
        return "".join(caps[:3])
    return "".join(letters[:2]).capitalize()


def _centered(draw: ImageDraw.ImageDraw, box: Tuple[int, int, int, int], text: str, face, fill: Color) -> None:
    left, top, right, bottom = draw.textbbox((0, 0), text, font=face)
    x = box[0] + (box[2] - box[0] - (right - left)) / 2 - left
    y = box[1] + (box[3] - box[1] - (bottom - top)) / 2 - top
    draw.text((x, y), text, font=face, fill=fill)


def app_icon(app_name: str, app_id: str, size: int = 1024) -> Image.Image:
    width, height = size, max(2, int(size * 9 / 16))
    canvas = Image.new("RGB", (width, height), CARD_BG)
    draw = ImageDraw.Draw(canvas)
    side = int(height * 0.56)
    left, top = (width - side) // 2, int(height * 0.12)
    draw.rounded_rectangle([left, top, left + side, top + side], radius=side // 5, fill=tint(app_id))
    _centered(draw, (left, top, left + side, top + side), monogram(app_name), font(int(side * 0.42)), CARD_BG)
    _centered(draw, (0, top + side, width, height), app_name, font(int(height * 0.09)), CARD_INK)
    return canvas


def kind_card(label: str, lines: Sequence[str], key: str, size: int = 1024) -> Image.Image:
    width, height = size, max(2, int(size * 9 / 16))
    canvas = Image.new("RGB", (width, height), CARD_BG)
    draw = ImageDraw.Draw(canvas)
    band = int(height * 0.5)
    draw.rectangle([0, 0, width, band], fill=tint(key))
    _centered(draw, (0, 0, width, band), label.upper()[:8], font(int(band * 0.42)), CARD_BG)
    face = font(int(height * 0.07))
    y = band + int(height * 0.06)
    for index, line in enumerate(list(lines)[:3]):
        _centered(draw, (0, y, width, y + int(height * 0.12)), line[:48], face, CARD_INK if index == 0 else CARD_DIM)
        y += int(height * 0.13)
    return canvas


def wrap(text: str, face, width: int, draw: ImageDraw.ImageDraw) -> List[str]:
    out: List[str] = []
    for para in text.splitlines():
        words, line = para.split(), ""
        if not words:
            out.append("")
            continue
        for word in words:
            trial = f"{line} {word}".strip()
            if draw.textlength(trial, font=face) <= width or not line:
                line = trial
            else:
                out.append(line)
                line = word
        out.append(line)
    return out


def text_page(text: str, heading: str = "", size: int = 1024) -> Image.Image:
    width, height = int(size * 0.75), size
    canvas = Image.new("RGB", (width, height), PAGE_BG)
    draw = ImageDraw.Draw(canvas)
    margin = int(width * 0.08)
    y = margin
    if heading:
        head = font(int(width * 0.05))
        draw.text((margin, y), heading[:60], font=head, fill=PAGE_INK)
        y += int(width * 0.08)
    body = font(int(width * 0.032))
    step = int(width * 0.045)
    for line in wrap(text[:6000], body, width - 2 * margin, draw):
        if y + step > height - margin:
            break
        draw.text((margin, y), line, font=body, fill=PAGE_INK)
        y += step
    return canvas


def swatches(colors: Sequence[Color], size: int = 1024) -> Image.Image:
    width, height = size, max(2, int(size * 9 / 16))
    canvas = Image.new("RGB", (width, height), CARD_BG)
    draw = ImageDraw.Draw(canvas)
    shown = list(colors)[:64] or [CARD_DIM]
    cols = min(8, len(shown))
    rows = (len(shown) + cols - 1) // cols
    cell_w, cell_h = width / cols, height / rows
    for i, color in enumerate(shown):
        x, y = (i % cols) * cell_w, (i // cols) * cell_h
        draw.rectangle([x, y, x + cell_w, y + cell_h], fill=tuple(color))
    return canvas
