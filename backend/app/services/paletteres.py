import struct
from typing import Any, Dict, List, Tuple

from . import cards
from .assetkinds import Extract

MAX_COLOURS = 4096
SHOWN = 256


class PaletteError(ValueError):
    pass


def _lab_to_rgb(lightness: float, a: float, b: float) -> Tuple[int, int, int]:
    y = (lightness + 16) / 116
    x, z = y + a / 500, y - b / 200

    def inv(t: float) -> float:
        return t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787

    X, Y, Z = 0.95047 * inv(x), inv(y), 1.08883 * inv(z)
    lin = (3.2406 * X - 1.5372 * Y - 0.4986 * Z, -0.9689 * X + 1.8758 * Y + 0.0415 * Z, 0.0557 * X - 0.2040 * Y + 1.0570 * Z)

    def enc(c: float) -> int:
        c = max(0.0, min(1.0, c))
        v = 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
        return int(round(v * 255))

    return enc(lin[0]), enc(lin[1]), enc(lin[2])


def to_rgb(model: str, values: List[float]) -> Tuple[int, int, int]:
    if model == "RGB":
        return tuple(int(round(max(0.0, min(1.0, v)) * 255)) for v in values[:3])  # type: ignore[return-value]
    if model == "CMYK":
        c, m, y, k = values[:4]
        return tuple(int(round(255 * (1 - min(1.0, v)) * (1 - min(1.0, k)))) for v in (c, m, y))  # type: ignore[return-value]
    if model == "LAB":
        return _lab_to_rgb(values[0] * 100, values[1], values[2])
    grey = int(round(max(0.0, min(1.0, values[0])) * 255))
    return grey, grey, grey


def parse_ase(data: bytes) -> Tuple[List[Dict[str, Any]], int]:
    if data[:4] != b"ASEF" or len(data) < 12:
        raise PaletteError("Not an ASE palette")
    count = struct.unpack_from(">I", data, 8)[0]
    pos, colours, groups = 12, [], 0
    for _ in range(min(count, MAX_COLOURS * 2)):
        if pos + 6 > len(data):
            break
        kind, length = struct.unpack_from(">HI", data, pos)
        body = data[pos + 6:pos + 6 + length]
        pos += 6 + length
        if kind == 0xC001:
            groups += 1
        if kind != 0x0001 or len(body) < 2:
            continue
        chars = struct.unpack_from(">H", body, 0)[0]
        name = body[2:2 + chars * 2].decode("utf-16-be", "replace").rstrip("\x00")
        at = 2 + chars * 2
        model = body[at:at + 4].decode("ascii", "replace").strip().upper()
        width = {"RGB": 3, "CMYK": 4, "LAB": 3, "GRAY": 1}.get(model)
        if width is None or len(body) < at + 4 + width * 4:
            continue
        values = list(struct.unpack_from(f">{width}f", body, at + 4))
        rgb = to_rgb(model, values)
        colours.append({"name": name[:80], "model": model, "hex": "#%02x%02x%02x" % rgb})
        if len(colours) >= MAX_COLOURS:
            break
    return colours, groups


def extract(path: str, row: Dict[str, Any]) -> Extract:
    with open(path, "rb") as handle:
        data = handle.read(32 * 1024 * 1024)
    try:
        colours, groups = parse_ase(data)
    except PaletteError as exc:
        return Extract(meta={"error": str(exc)})
    rgb = [tuple(int(c["hex"][i:i + 2], 16) for i in (1, 3, 5)) for c in colours]
    meta = {"format": "ASE", "colours": len(colours), "groups": groups,
            "models": sorted({c["model"] for c in colours}), "swatches": colours[:SHOWN]}
    return Extract(meta=meta, pages=len(colours), text=" ".join(c["name"] for c in colours if c["name"]),
                   preview=cards.swatches(rgb) if rgb else None)
