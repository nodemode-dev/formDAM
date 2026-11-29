import io
import os
import re
import struct
import zipfile
from typing import Any, List, Optional, Tuple, Union

from . import gpsscrub, zipsafe

EXR_MAGIC = b"\x76\x2f\x31\x01"
EXR_LOCATION = {"latitude", "longitude", "altitude"}
DPX_USER_START = 2048
RASTER_MEMBERS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}
TEXT_MEMBERS = {".json", ".xml", ".rels", ".txt", ".md", ".csv", ".tsv", ".srt", ".vtt", ".svg", ".html", ".htm", ".css",
                ".cube", ".3dl", ".obj", ".mtl", ".gltf", ".usda", ".step", ".stp", ".iges", ".igs", ".idml", ".plist", ".yaml", ".yml", ".toml", ".ini"}
ARCHIVE_MEMBERS = {".zip", ".lottie", ".formpkg"}
FONT_MEMBERS = {".ttf", ".otf", ".woff", ".woff2"}
NAMED_BINARY = {".ase"}
MAX_DEPTH = zipsafe.MAX_DEPTH
XMP_GPS_VALUE = re.compile(rb"GPS(?:Dest)?(?:Latitude|Longitude)[\"']?\s*(?:=\s*[\"']\s*[^\"'\s]|>\s*[^<\s]|:\s*[\"']?\s*[^\"'\s,}\]])",
                           re.IGNORECASE)
JSON_LATLON = re.compile(rb"[\"'](?:lat|latitude|lon|lng|long|longitude)[\"']\s*:\s*[\"']?\s*-?\d", re.IGNORECASE)
EXR_TEXT_SCAN = 1 << 16
Source = Union[str, bytes]


class LocationRemains(ValueError):
    pass


class FlattenAvailable(LocationRemains):
    pass


def _exr_part(data: bytes, pos: int, attrs: list) -> Tuple[int, bool]:
    while pos < len(data):
        if data[pos] == 0:
            return pos + 1, True
        name_end = data.find(b"\x00", pos)
        type_end = data.find(b"\x00", name_end + 1) if name_end > pos else -1
        if type_end < 0 or type_end + 5 > len(data):
            return pos, False
        size = struct.unpack_from("<I", data, type_end + 1)[0]
        start = type_end + 5
        if start + size > len(data) or start + size <= pos:
            return pos, False
        attrs.append((data[pos:name_end].decode("latin-1"), data[name_end + 1:type_end].decode("latin-1"), start, size, pos))
        pos = start + size
    return pos, False


def exr_header(data: bytes) -> Tuple[List[Tuple[str, str, int, int, int]], bool]:
    if data[:4] != EXR_MAGIC or len(data) < 9:
        return [], False
    attrs: list = []
    pos, complete = _exr_part(data, 8, attrs)
    if not complete or not data[5] & 0x10:
        return attrs, complete
    while pos < len(data):
        if data[pos] == 0:
            return attrs, True
        pos, complete = _exr_part(data, pos, attrs)
        if not complete:
            return attrs, False
    return attrs, False


def wipe_exr(data: bytes) -> bytes:
    attrs, complete = exr_header(data)
    if not complete:
        raise LocationRemains("an EXR header could not be read to the end")
    buf = bytearray(data)
    for name, _kind, start, size, name_at in attrs:
        if name.lower() in EXR_LOCATION:
            buf[name_at:name_at + len(name)] = b"x" * len(name)
            buf[start:start + size] = b"\x00" * size
    return bytes(buf)


def exr_located(data: bytes) -> bool:
    attrs, complete = exr_header(data)
    return not complete or any(attr[0].lower() in EXR_LOCATION for attr in attrs)


def wipe_dpx(data: bytes) -> bytes:
    magic = data[:4]
    if magic not in (b"SDPX", b"XPDS") or len(data) < DPX_USER_START:
        raise LocationRemains("a DPX header could not be read")
    order = ">" if magic == b"SDPX" else "<"
    image_at, = struct.unpack_from(f"{order}I", data, 4)
    user_len, = struct.unpack_from(f"{order}I", data, 32)
    end = min(len(data), image_at if image_at >= DPX_USER_START else len(data), DPX_USER_START + user_len)
    if user_len and end <= DPX_USER_START:
        raise LocationRemains("a DPX user data block could not be placed")
    buf = bytearray(data)
    if end > DPX_USER_START:
        buf[DPX_USER_START:end] = b"\x00" * (end - DPX_USER_START)
    return bytes(buf)


def raster_located(data: bytes) -> Optional[bool]:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as img:
            gps = img.getexif().get_ifd(gpsscrub.GPS_TAG)
        if gps.get(2) or gps.get(4):
            return True
    except Exception:
        return None
    return bool(XMP_GPS_VALUE.search(data))


def text_located(data: bytes) -> bool:
    if XMP_GPS_VALUE.search(data):
        return True
    if JSON_LATLON.search(data):
        return True
    for start in (0, 1):
        body = data[start:]
        for codec in ("utf-16-le", "utf-16-be"):
            wide = body[: len(body) - len(body) % 2].decode(codec, "ignore").encode("utf-8", "ignore")
            if XMP_GPS_VALUE.search(wide):
                return True
    return False


def clean_member(name: str, data: bytes, depth: int = 0, budget: Optional[zipsafe.Budget] = None) -> bytes:
    ext = os.path.splitext(name)[1].lower()
    if ext in ARCHIVE_MEMBERS or data[:4] == b"PK\x03\x04":
        if depth >= MAX_DEPTH:
            raise LocationRemains(f"{name} nests archives too deeply to check")
        out = io.BytesIO()
        _strip_archive(io.BytesIO(data), out, depth + 1, budget or zipsafe.Budget())
        return out.getvalue()
    if ext == ".exr":
        clean = wipe_exr(data)
        if exr_located(clean) or text_located(clean[:EXR_TEXT_SCAN]):
            raise LocationRemains(f"{name} still carries a location")
        return clean
    if ext == ".dpx":
        return wipe_dpx(data)
    if ext in RASTER_MEMBERS:
        clean = gpsscrub.scrub(data)
        if raster_located(clean) is not False or text_located(clean):
            raise LocationRemains(f"location could not be ruled out in {name}")
        return clean
    if ext in TEXT_MEMBERS or _json_text(data):
        clean = gpsscrub.scrub(data)
        if text_located(clean):
            raise LocationRemains(f"{name} still carries a location")
        return clean
    if ext == ".pdf" or data[:5] == b"%PDF-":
        from . import pdfstrip

        return pdfstrip.clean_pdf(name, data)
    if ext in FONT_MEMBERS:
        if text_located(_font_tables(data)):
            raise LocationRemains(f"{name} still carries a location")
        return data
    if ext in NAMED_BINARY:
        if text_located(data):
            raise LocationRemains(f"{name} still carries a location")
        return data
    raise LocationRemains(f"{name} is a kind of file formDAM cannot check for a location")


def _json_text(data: bytes) -> bool:
    head = data[:64].lstrip()
    if head[:1] not in (b"{", b"["):
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _font_tables(data: bytes) -> bytes:
    if data[:4] not in (b"wOFF", b"wOF2"):
        return data
    try:
        from fontTools.ttLib import TTFont

        font = TTFont(io.BytesIO(data))
        font.flavor = None
        out = io.BytesIO()
        font.save(out)
        return out.getvalue()
    except Exception as exc:
        raise LocationRemains("a font's tables could not be read") from exc


def _strip_archive(source: Any, target: Any, depth: int, budget: zipsafe.Budget) -> None:
    try:
        with zipfile.ZipFile(source) as archive, zipfile.ZipFile(target, "w", allowZip64=True) as out:
            for info in zipsafe.members(archive, budget):
                budget.count()
                raw = b"" if info.is_dir() else zipsafe.read_member(archive, info, budget)
                data = b"" if info.is_dir() else clean_member(info.filename, raw, depth, budget)
                copy = zipfile.ZipInfo(info.filename, date_time=info.date_time)
                copy.compress_type = info.compress_type
                copy.external_attr = info.external_attr
                out.writestr(copy, data)
    except zipsafe.ArchiveTooLarge as exc:
        raise LocationRemains(str(exc)) from exc


def strip_zip(src: Source, dest: str) -> None:
    source: Any = io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src
    outer = len(src) if isinstance(src, (bytes, bytearray)) else os.path.getsize(src)
    _strip_archive(source, dest, 0, zipsafe.Budget(total_cap=max(zipsafe.TOTAL_CAP, outer * 4)))


def _is_zip(src: Source) -> bool:
    if isinstance(src, (bytes, bytearray)):
        return bytes(src[:4]) == b"PK\x03\x04"
    with open(src, "rb") as handle:
        return handle.read(4) == b"PK\x03\x04"


def strip_file(row, src: Source, dest: str, flatten: bool = False) -> None:
    try:
        if row["kind"] == "sequence" or _is_zip(src):
            try:
                strip_zip(src, dest)
            except FlattenAvailable as exc:
                raise LocationRemains(str(exc)) from exc
            return
        if isinstance(src, (bytes, bytearray)):
            data = bytes(src)
        else:
            with open(src, "rb") as handle:
                data = handle.read()
        name = row["name"] if "name" in row.keys() else os.path.basename(dest)
        try:
            clean = clean_member(name, data)
        except FlattenAvailable:
            if not flatten:
                raise
            from . import pdfflatten

            clean = pdfflatten.flatten(name, data)
        with open(dest, "wb") as handle:
            handle.write(clean)
        found = gpsscrub.has_gps(dest)
        ext = os.path.splitext(name)[1].lower()
        raster = ext in RASTER_MEMBERS
        verified = clean[:5] == b"%PDF-" and ext not in TEXT_MEMBERS
        if found is True:
            raise LocationRemains("location could not be removed from this file")
        if row["lat"] is not None and not verified and not (raster and found is False and raster_located(clean) is False):
            raise LocationRemains("this item has a location and the file cannot be shown to be free of it")
    except Exception as exc:
        if os.path.exists(dest):
            os.remove(dest)
        if isinstance(exc, (LocationRemains, OSError)):
            raise
        raise LocationRemains(f"this file could not be checked for a location ({type(exc).__name__})") from exc
