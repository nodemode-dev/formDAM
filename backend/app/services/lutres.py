from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

from . import cards
from .assetkinds import Extract

MAX_SIZE = 129
TEST_W, TEST_H = 512, 288


class LutError(ValueError):
    pass


def parse_cube(text: str) -> Tuple[np.ndarray, Dict[str, Any]]:
    size, dims, title = 0, 3, ""
    lo, hi = np.zeros(3), np.ones(3)
    rows: List[List[float]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        head = line.split()[0].upper()
        if head == "TITLE":
            title = line[5:].strip().strip('"')
        elif head in ("LUT_3D_SIZE", "LUT_1D_SIZE"):
            size, dims = int(line.split()[1]), 3 if head == "LUT_3D_SIZE" else 1
        elif head == "DOMAIN_MIN":
            lo = np.array([float(v) for v in line.split()[1:4]])
        elif head == "DOMAIN_MAX":
            hi = np.array([float(v) for v in line.split()[1:4]])
        elif head[0].isdigit() or head[0] in "-.":
            rows.append([float(v) for v in line.split()[:3]])
    if not size or size > (MAX_SIZE if dims == 3 else 65536):
        raise LutError("No LUT size in this file")
    want = size ** 3 if dims == 3 else size
    if len(rows) != want:
        raise LutError(f"Expected {want} entries, found {len(rows)}")
    table = np.array(rows, dtype=np.float32)
    table = (table - lo) / np.where(hi - lo == 0, 1, hi - lo)
    if dims == 3:
        table = table.reshape(size, size, size, 3)
    return table, {"title": title, "type": f"{dims}D", "size": size, "format": "Cube"}


def parse_3dl(text: str) -> Tuple[np.ndarray, Dict[str, Any]]:
    lines = [ln.split("#", 1)[0].split() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln and all(p.lstrip("-").isdigit() for p in ln)]
    if lines and len(lines[0]) != 3:
        lines = lines[1:]
    size = round(len(lines) ** (1 / 3))
    if size < 2 or size ** 3 != len(lines) or size > MAX_SIZE:
        raise LutError("This 3DL file does not hold a cube of entries")
    data = np.array([[int(v) for v in ln[:3]] for ln in lines], dtype=np.float32)
    top = float(data.max()) or 1.0
    depth = next((bits for bits in (8, 10, 12, 14, 16) if top <= 2 ** bits - 1), 16)
    table = (data / (2 ** depth - 1)).reshape(size, size, size, 3).transpose(2, 1, 0, 3)
    return table, {"type": "3D", "size": size, "format": f"3DL ({depth}-bit)"}


def apply(table: np.ndarray, rgb: np.ndarray) -> np.ndarray:
    values = np.clip(rgb.astype(np.float32), 0, 1)
    if table.ndim == 2:
        idx = values * (len(table) - 1)
        out = np.empty_like(values)
        for c in range(3):
            out[..., c] = np.interp(idx[..., c], np.arange(len(table)), table[:, c])
        return np.clip(out, 0, 1)
    size = table.shape[0]
    scaled = values * (size - 1)
    base = np.clip(np.floor(scaled).astype(int), 0, size - 2)
    frac = scaled - base
    r0, g0, b0 = base[..., 0], base[..., 1], base[..., 2]
    fr, fg, fb = (frac[..., i:i + 1] for i in range(3))
    out = np.zeros_like(values)
    for dr in (0, 1):
        for dg in (0, 1):
            for db in (0, 1):
                weight = (fr if dr else 1 - fr) * (fg if dg else 1 - fg) * (fb if db else 1 - fb)
                out += weight * table[b0 + db, g0 + dg, r0 + dr]
    return np.clip(out, 0, 1)


def sample_image() -> np.ndarray:
    x = np.linspace(0, 1, TEST_W, dtype=np.float32)
    hue = np.stack([np.clip(np.abs(x * 6 - 3) - 1, 0, 1), np.clip(2 - np.abs(x * 6 - 2), 0, 1),
                    np.clip(2 - np.abs(x * 6 - 4), 0, 1)], axis=-1)
    rows = []
    for y in range(TEST_H):
        band = y / TEST_H
        if band < 0.4:
            rows.append(hue * (0.35 + band * 1.6))
        elif band < 0.7:
            rows.append(np.repeat(x[:, None], 3, axis=1))
        else:
            patches = np.array([[0.87, 0.67, 0.55], [0.55, 0.38, 0.28], [0.35, 0.55, 0.25], [0.25, 0.4, 0.65]], dtype=np.float32)
            rows.append(patches[np.minimum((x * 4).astype(int), 3)])
    return np.stack(rows)


def before_after(table: np.ndarray) -> Image.Image:
    before = sample_image()
    after = apply(table, before)
    pair = np.concatenate([before, np.ones((TEST_H, 8, 3), dtype=np.float32) * 0.1, after], axis=1)
    img = Image.fromarray((pair * 255 + 0.5).astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(img)
    face = cards.font(16)
    draw.text((10, TEST_H - 26), "Before", font=face, fill=(255, 255, 255))
    draw.text((TEST_W + 18, TEST_H - 26), "After", font=face, fill=(255, 255, 255))
    return img


def load(path: str) -> Tuple[np.ndarray, Dict[str, Any]]:
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        text = handle.read(64 * 1024 * 1024)
    return parse_3dl(text) if path.lower().endswith(".3dl") else parse_cube(text)


def extract(path: str, row: Dict[str, Any]) -> Extract:
    try:
        table, meta = load(path)
    except (LutError, ValueError, OSError) as exc:
        return Extract(meta={"error": str(exc) or "This LUT could not be read"})
    preview: Optional[Image.Image] = before_after(table)
    return Extract(meta=meta, title=meta.get("title") or None, preview=preview)
