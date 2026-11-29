import io
import os
import re
import struct
import tempfile
import time
import zipfile
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from PIL import Image

from . import classify, imagex
from .assetkinds import Extract

FRAME_NAME = re.compile(r"^(?P<prefix>.*?)(?P<num>\d+)\.(?P<ext>[A-Za-z0-9]+)$")
MIN_FRAMES = {"exr": 2, "dpx": 2, "png": 10, "tif": 10, "tiff": 10}
DEFAULT_RATE = 24.0
RENDER_PAD = 4
SEQUENCE_MIME = "application/zip"
EXR_MAGIC = b"\x76\x2f\x31\x01"
EXR_HEADER_CAP = 1 << 16


@dataclass(frozen=True)
class FrameSequence:
    folder: str
    prefix: str
    ext: str
    pad: int
    frames: Tuple[str, ...]
    numbers: Tuple[int, ...]

    @property
    def first(self) -> int:
        return self.numbers[0]

    @property
    def last(self) -> int:
        return self.numbers[-1]

    def label(self) -> str:
        stem = self.prefix.rstrip("._- ") or os.path.basename(self.folder.rstrip(os.sep)) or "frames"
        return f"{stem}.[{self.first:0{self.pad}d}-{self.last:0{self.pad}d}].{self.ext}.zip"


def _accepts(ext: str, numbers: Sequence[int]) -> bool:
    need = MIN_FRAMES.get(ext)
    if need is None or len(numbers) < need:
        return False
    if ext in ("exr", "dpx"):
        return True
    return numbers[-1] - numbers[0] + 1 == len(numbers)


def _looks_rendered(pad: int, frames: Sequence[str]) -> bool:
    if pad < RENDER_PAD:
        return False
    sizes = set()
    for path in frames:
        try:
            with Image.open(path) as img:
                sizes.add(img.size)
        except Exception:
            return False
        if len(sizes) > 1:
            return False
    return True


def group(folder: str, names: Sequence[str]) -> Tuple[List[FrameSequence], List[str]]:
    buckets: Dict[Tuple[str, str, int], List[Tuple[int, str]]] = {}
    for name in names:
        match = FRAME_NAME.match(name)
        ext = match.group("ext").lower() if match else ""
        if not match or ext not in classify.SEQUENCE_EXTS:
            continue
        key = (match.group("prefix"), ext, len(match.group("num")))
        buckets.setdefault(key, []).append((int(match.group("num")), name))
    found: List[FrameSequence] = []
    used = set()
    for (prefix, ext, pad), members in sorted(buckets.items()):
        members = sorted(members)
        numbers = tuple(n for n, _ in members)
        if len(set(numbers)) != len(numbers) or not _accepts(ext, numbers):
            continue
        frames = tuple(os.path.join(folder, n) for _, n in members)
        if ext not in ("exr", "dpx") and not _looks_rendered(pad, frames):
            continue
        found.append(FrameSequence(folder, prefix, ext, pad, frames, numbers))
        used.update(n for _, n in members)
    return found, [n for n in names if n not in used]


def pack(seq: FrameSequence, dest_dir: str) -> str:
    target = os.path.join(dest_dir, seq.label())
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        for path in seq.frames:
            stamp = max(time.localtime(os.path.getmtime(path))[:6], (1980, 1, 1, 0, 0, 0))
            info = zipfile.ZipInfo(os.path.basename(path), date_time=stamp)
            info.compress_type = zipfile.ZIP_STORED
            with open(path, "rb") as src, archive.open(info, "w", force_zip64=True) as out:
                while True:
                    block = src.read(1 << 20)
                    if not block:
                        break
                    out.write(block)
    return target


def import_sequence(seq: FrameSequence, move: bool = False) -> Dict[str, Any]:
    from . import libraryfs

    with tempfile.TemporaryDirectory(prefix="dam-seq-") as work:
        packed = pack(seq, work)
        result = libraryfs.import_one(packed, move=True, as_kind=("sequence", SEQUENCE_MIME, seq.ext))
    if move and result.get("status") == "imported":
        for path in seq.frames:
            try:
                os.unlink(path)
            except OSError:
                pass
    return result


def frame_names(archive: zipfile.ZipFile) -> List[Tuple[int, str]]:
    out = []
    for info in archive.infolist():
        match = FRAME_NAME.match(os.path.basename(info.filename))
        if match and not info.is_dir():
            out.append((int(match.group("num")), info.filename))
    return sorted(out)


def _exr_attrs(data: bytes) -> Dict[str, Any]:
    from .filestrip import exr_header

    attrs, _complete = exr_header(data)
    out: Dict[str, Any] = {}
    for name, kind, start, size, _name_at in attrs:
        value = data[start:start + size]
        if kind == "box2i" and size == 16:
            out[name] = struct.unpack("<4i", value)
        elif kind == "rational" and size == 8:
            num, den = struct.unpack("<iI", value)
            out[name] = num / den if den else None
    return out


def _dpx_info(data: bytes) -> Dict[str, Any]:
    magic = data[:4]
    if magic not in (b"SDPX", b"XPDS") or len(data) < 1944:
        return {}
    order = ">" if magic == b"SDPX" else "<"
    width, height = struct.unpack_from(f"{order}II", data, 772)
    out: Dict[str, Any] = {"size": (width, height)}
    for offset in (1724, 1940):
        rate = struct.unpack_from(f"{order}f", data, offset)[0]
        if 0 < rate < 1000:
            out["rate"] = float(rate)
            break
    return out


def frame_facts(ext: str, data: bytes) -> Dict[str, Any]:
    if ext == "exr":
        attrs = _exr_attrs(data[:EXR_HEADER_CAP])
        box = attrs.get("dataWindow") or attrs.get("displayWindow")
        facts: Dict[str, Any] = {}
        if box:
            facts["size"] = (box[2] - box[0] + 1, box[3] - box[1] + 1)
        if attrs.get("framesPerSecond"):
            facts["rate"] = float(attrs["framesPerSecond"])
        return facts
    if ext == "dpx":
        return _dpx_info(data)
    try:
        with Image.open(io.BytesIO(data)) as img:
            return {"size": img.size}
    except Exception:
        return {}


def decode_frame(ext: str, data: bytes) -> Optional[Image.Image]:
    if ext in imagex.EXTRA_EXTS:
        return imagex.open_extra(data, f"frame.{ext}", 2048)
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            return img.convert("RGB")
    except Exception:
        return imagex.ffmpeg_still(data, ext)


def extract(path: str, row: Dict[str, Any]) -> Extract:
    ext = (row.get("subkind") or "").lower()
    from . import zipsafe

    budget = zipsafe.Budget(total_cap=zipsafe.MEMBER_CAP * 2)
    with zipfile.ZipFile(path) as archive:
        if len(archive.infolist()) > zipsafe.MAX_MEMBERS * 5:
            return Extract(meta={"error": "This sequence holds too many files"})
        names = frame_names(archive)
        if not names:
            return Extract(meta={"error": "No numbered frames in this sequence"})
        numbers = [n for n, _ in names]
        try:
            first_bytes = zipsafe.read_member(archive, archive.getinfo(names[0][1]), budget)
            middle_bytes = zipsafe.read_member(archive, archive.getinfo(names[len(names) // 2][1]), budget)
        except zipsafe.ArchiveTooLarge as exc:
            return Extract(meta={"error": str(exc)})
    facts = frame_facts(ext, first_bytes)
    rate = facts.get("rate") or DEFAULT_RATE
    size = facts.get("size")
    missing = numbers[-1] - numbers[0] + 1 - len(numbers)
    meta = {"format": ext.upper(), "first": numbers[0], "last": numbers[-1], "frames": len(numbers), "missing": missing,
            "rate": round(rate, 3), "rate_from": "file" if facts.get("rate") else "default"}
    preview = decode_frame(ext, middle_bytes)
    if size is None and preview is not None:
        size = preview.size
    return Extract(meta=meta, pages=len(numbers), duration=len(numbers) / rate, preview=preview,
                   width=size[0] if size else None, height=size[1] if size else None)


def strip_location(src: Union[str, bytes], dest: str) -> None:
    from . import filestrip

    filestrip.strip_zip(src, dest)
