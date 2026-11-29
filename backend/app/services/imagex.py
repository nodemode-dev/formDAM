import io
import logging
import os
import re
import struct
import subprocess
import tempfile
import zlib
from typing import Optional, Tuple, Union

import numpy as np
from PIL import Image

from ..dedup.visual import ffmpeg_path

logger = logging.getLogger(__name__)

Source = Union[str, bytes]
FLOAT_STILLS = {"exr", "hdr"}
FFMPEG_STILLS = {"exr", "hdr", "dpx", "jxl", "psb"}
VECTOR = {"svg", "svgz"}
EXTRA_EXTS = FFMPEG_STILLS | VECTOR
DECODE_TIMEOUT = 120
SVG_DEFAULT = 1024
SVG_MAX = 4096
SVG_INFLATE_CAP = 64 * 1024 * 1024
STILL_SCALE = "scale=w='min(4096,iw)':h='min(4096,ih)':force_original_aspect_ratio=decrease"
PSB_THUMB_IDS = (1036, 1033)
SVG_TAG = re.compile(rb"<svg\b[^>]*>", re.IGNORECASE | re.DOTALL)
SVG_ATTR = re.compile(rb'\b(width|height|viewBox)\s*=\s*["\']([^"\']*)["\']', re.IGNORECASE)


def ext_of(name: str) -> str:
    return os.path.splitext(name)[1].lstrip(".").lower()


def _bytes(src: Source) -> bytes:
    if isinstance(src, (bytes, bytearray)):
        return bytes(src)
    with open(src, "rb") as handle:
        return handle.read()


def _spill(data: bytes, ext: str) -> str:
    from ..config import cache_dir

    folder = os.path.join(cache_dir(), "tmp")
    os.makedirs(folder, exist_ok=True)
    fd, path = tempfile.mkstemp(dir=folder, suffix=f".{ext or 'bin'}")
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    return path


def _run_ffmpeg(output: list, src: Source, ext: str = "") -> Optional[bytes]:
    binary = ffmpeg_path()
    if not binary:
        return None
    spilled = _spill(bytes(src), ext) if isinstance(src, (bytes, bytearray)) else None
    try:
        cmd = [binary, "-hide_banner", "-loglevel", "error", "-i", spilled or src, *output]
        done = subprocess.run(cmd, capture_output=True, timeout=DECODE_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        if spilled:
            try:
                os.unlink(spilled)
            except OSError:
                pass
    return done.stdout if done.returncode == 0 and done.stdout else None


def parse_pfm(data: bytes) -> Optional[np.ndarray]:
    parts = data.split(b"\n", 3)
    if len(parts) < 4 or parts[0] not in (b"PF", b"Pf"):
        return None
    try:
        width, height = (int(v) for v in parts[1].split())
        scale = float(parts[2])
    except ValueError:
        return None
    channels = 3 if parts[0] == b"PF" else 1
    order = "<f4" if scale < 0 else ">f4"
    count = width * height * channels
    body = np.frombuffer(parts[3][: count * 4], dtype=order)
    if body.size != count:
        return None
    return np.flipud(body.reshape(height, width, channels))


def tonemap(linear: np.ndarray) -> Image.Image:
    rgb = np.nan_to_num(np.clip(linear.astype(np.float32), 0, None))
    if rgb.shape[2] == 1:
        rgb = np.repeat(rgb, 3, axis=2)
    luminance = 0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]
    key = float(np.exp(np.mean(np.log(luminance + 1e-6))))
    scaled = rgb * (0.18 / max(key, 1e-6))
    mapped = scaled / (1.0 + scaled)
    encoded = np.where(mapped <= 0.0031308, mapped * 12.92, 1.055 * np.power(mapped, 1 / 2.4) - 0.055)
    return Image.fromarray((np.clip(encoded, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")


def _float_still(src: Source, ext: str) -> Optional[Image.Image]:
    data = _run_ffmpeg(["-frames:v", "1", "-vf", STILL_SCALE, "-f", "image2pipe", "-c:v", "pfm", "-pix_fmt", "gbrpf32le", "pipe:1"], src, ext)
    pixels = parse_pfm(data) if data else None
    return tonemap(pixels) if pixels is not None else None


def ffmpeg_still(src: Source, ext: str = "") -> Optional[Image.Image]:
    data = _run_ffmpeg(["-frames:v", "1", "-vf", STILL_SCALE, "-f", "image2pipe", "-c:v", "png", "pipe:1"], src, ext)
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            return img.convert("RGBA" if "A" in img.getbands() else "RGB")
    except Exception:
        return None


def psd_thumbnail(data: bytes) -> Optional[Image.Image]:
    if len(data) < 30 or data[:4] != b"8BPS":
        return None
    pos = 26
    pos += 4 + struct.unpack_from(">I", data, pos)[0]
    if pos + 4 > len(data):
        return None
    end = pos + 4 + struct.unpack_from(">I", data, pos)[0]
    pos += 4
    while pos + 12 <= min(end, len(data)):
        if data[pos:pos + 4] != b"8BIM":
            return None
        ident = struct.unpack_from(">H", data, pos + 4)[0]
        name_len = data[pos + 6]
        pos += 6 + 1 + name_len + ((1 + name_len) % 2)
        size = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        if ident in PSB_THUMB_IDS and size > 28:
            try:
                with Image.open(io.BytesIO(data[pos + 28:pos + size])) as img:
                    img.load()
                    return img.convert("RGB")
            except Exception:
                return None
        pos += size + (size % 2)
    return None


def svg_size(data: bytes) -> Optional[Tuple[int, int]]:
    head = data[:8192]
    if head[:2] == b"\x1f\x8b":
        try:
            head = zlib.decompressobj(31).decompress(data, 8192)
        except zlib.error:
            return None
    tag = SVG_TAG.search(head)
    if not tag:
        return None
    attrs = {key.decode().lower(): value.decode("utf-8", "replace") for key, value in SVG_ATTR.findall(tag.group(0))}

    def number(raw: str) -> Optional[float]:
        match = re.match(r"\s*([0-9.]+)\s*(px)?\s*$", raw or "")
        return float(match.group(1)) if match else None

    width, height = number(attrs.get("width", "")), number(attrs.get("height", ""))
    if (not width or not height) and attrs.get("viewbox"):
        bits = re.split(r"[\s,]+", attrs["viewbox"].strip())
        if len(bits) == 4:
            try:
                width, height = float(bits[2]), float(bits[3])
            except ValueError:
                return None
    if not width or not height:
        return None
    return int(round(width)), int(round(height))


CSS_URL = re.compile(r"url\(\s*['\"]?\s*([^)'\"\s]*)", re.IGNORECASE)
CSS_IMPORT = re.compile(r"@import", re.IGNORECASE)


def _local_ref(value: str) -> bool:
    ref = value.strip()
    return ref.startswith("#") or ref.lower().startswith("data:")


def _css_is_local(text: str) -> bool:
    return not CSS_IMPORT.search(text) and all(_local_ref(found) for found in CSS_URL.findall(text))


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _clean_element(node) -> None:
    for child in list(node):
        if _drop_child(child):
            node.remove(child)
        else:
            _clean_element(child)
    for key, value in list(node.attrib.items()):
        name = _local_name(key)
        if name == "href" and not _local_ref(value):
            del node.attrib[key]
        elif "url(" in value.lower() and not _css_is_local(value):
            del node.attrib[key]


def _drop_child(child) -> bool:
    name = _local_name(child.tag)
    if name in ("script", "foreignobject"):
        return True
    if name == "style" and not _css_is_local("".join(child.itertext())):
        return True
    hrefs = [v for k, v in child.attrib.items() if _local_name(k) == "href"]
    return any(not _local_ref(v) for v in hrefs)


def sanitise_svg(data: bytes) -> Optional[bytes]:
    import xml.etree.ElementTree as ET

    from . import safexml

    try:
        body = safexml.check(data)
        root = ET.fromstring(body)
    except (safexml.UnsafeXml, ET.ParseError):
        return None
    if _local_name(root.tag) != "svg":
        return None
    _clean_element(root)
    for key, value in list(root.attrib.items()):
        if _local_name(key) == "href" and not _local_ref(value):
            del root.attrib[key]
    return ET.tostring(root)


def gunzip_capped(data: bytes, cap: int) -> bytes:
    inflater = zlib.decompressobj(31)
    plain = inflater.decompress(data, cap + 1)
    if len(plain) > cap or inflater.unconsumed_tail:
        raise ValueError("this SVGZ expands past the size limit")
    return plain


def render_svg(data: bytes, max_long: Optional[int]) -> Optional[Image.Image]:
    try:
        import resvg_py
    except ImportError:
        return None
    size = svg_size(data) or (SVG_DEFAULT, SVG_DEFAULT)
    target = min(max_long or max(size), SVG_MAX)
    scale = target / max(size)
    width = max(1, int(round(size[0] * scale)))
    with tempfile.TemporaryDirectory(prefix="dam-svg-") as empty:
        try:
            if data[:2] == b"\x1f\x8b":
                data = gunzip_capped(data, SVG_INFLATE_CAP)
            safe = sanitise_svg(data)
            if safe is None:
                return None
            png = resvg_py.svg_to_bytes(svg_string=safe.decode("utf-8", "replace"), width=width, resources_dir=empty)
        except (ValueError, OSError, UnicodeError, zlib.error, EOFError, RecursionError) as exc:
            logger.info("svg render failed: %s", exc)
            return None
    try:
        with Image.open(io.BytesIO(bytes(png))) as img:
            img.load()
            return img.convert("RGBA")
    except Exception:
        return None


def open_extra(src: Source, name: str, max_long: Optional[int] = None) -> Optional[Image.Image]:
    ext = ext_of(name)
    if ext in VECTOR:
        return render_svg(_bytes(src), max_long)
    if ext in FLOAT_STILLS:
        img = _float_still(src, ext)
    elif ext == "psb":
        data = _bytes(src)
        img = ffmpeg_still(data, ext) or psd_thumbnail(data)
    else:
        img = ffmpeg_still(src, ext)
    if img is not None and max_long and max(img.size) > max_long:
        img.thumbnail((max_long, max_long), Image.Resampling.LANCZOS)
    return img


def extra_size(path: str, name: str) -> Optional[Tuple[int, int]]:
    ext = ext_of(name)
    if ext in VECTOR:
        try:
            with open(path, "rb") as handle:
                return svg_size(handle.read(65536))
        except OSError:
            return None
    if ext == "psb":
        try:
            with open(path, "rb") as handle:
                head = handle.read(26)
            if head[:4] == b"8BPS":
                height, width = struct.unpack_from(">II", head, 14)
                return width, height
        except OSError:
            return None
    from . import mediainfo

    data = mediainfo.probe(path)
    stream = (data or {}).get("streams", [{}])
    first = stream[0] if stream else {}
    if first.get("width") and first.get("height"):
        return int(first["width"]), int(first["height"])
    return None
