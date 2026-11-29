import logging
from typing import Any, Dict, Optional

from PIL import Image, ImageDraw, ImageFont

from . import cards
from .assetkinds import Extract

logger = logging.getLogger(__name__)

SAMPLE_LINES = ("Aa Bb Cc Dd Ee Ff Gg Hh", "The quick brown fox jumps over the lazy dog", "0123456789 .,;:!? &@#")
NAME_IDS = {"family": 1, "style": 2, "full_name": 4, "version": 5, "designer": 9, "licence": 13}
FLAVOURS = {"woff": "WOFF", "woff2": "WOFF2"}


def _names(path: str) -> Dict[str, Any]:
    try:
        from fontTools.ttLib import TTFont

        font = TTFont(path, lazy=True, fontNumber=0)
    except Exception as exc:
        logger.info("font tables unreadable: %s", exc)
        return {}
    out: Dict[str, Any] = {}
    try:
        names = font["name"]
        for key, ident in NAME_IDS.items():
            record = names.getDebugName(ident)
            if record:
                out[key] = record.strip()[:300]
        out["glyphs"] = int(font["maxp"].numGlyphs)
        out["outlines"] = "PostScript (CFF)" if "CFF " in font or "CFF2" in font else "TrueType"
        if "fvar" in font:
            out["axes"] = [axis.axisTag for axis in font["fvar"].axes]
        out["format"] = FLAVOURS.get(font.flavor or "", "OpenType" if "CFF " in font else "TrueType")
    except Exception as exc:
        logger.info("font tables incomplete: %s", exc)
    finally:
        font.close()
    return out


def specimen(path: str, title: str, size: int = 1024) -> Optional[Image.Image]:
    width, height = size, int(size * 0.62)
    canvas = Image.new("RGB", (width, height), cards.PAGE_BG)
    draw = ImageDraw.Draw(canvas)
    margin = int(width * 0.05)
    try:
        y = margin
        for line, scale in ((title, 0.075), (SAMPLE_LINES[0], 0.06), (SAMPLE_LINES[1], 0.04), (SAMPLE_LINES[2], 0.04)):
            face = ImageFont.truetype(path, max(8, int(width * scale)))
            draw.text((margin, y), line, font=face, fill=cards.PAGE_INK)
            y += int(width * scale * 1.5)
    except (OSError, ValueError) as exc:
        logger.info("font specimen failed: %s", exc)
        return None
    return canvas


def extract(path: str, row: Dict[str, Any]) -> Extract:
    meta = _names(path)
    try:
        family, style = ImageFont.truetype(path, 24).getname()
        meta.setdefault("family", family)
        meta.setdefault("style", style)
    except (OSError, ValueError):
        meta.setdefault("error", "This font could not be opened")
    title = " ".join(part for part in (meta.get("family"), meta.get("style")) if part) or row.get("name", "")
    return Extract(meta=meta, title=title or None, text=" ".join(str(meta.get(k, "")) for k in ("family", "style", "designer")),
                   preview=specimen(path, title))
