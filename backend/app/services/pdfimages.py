import struct
from typing import List, Tuple

JPEG_KEEP = {0xE0, 0xEE}
JPEG_ICC = b"ICC_PROFILE\x00"
JPX_BOXES = {b"jP  ", b"ftyp", b"rreq", b"jp2h", b"jp2c"}
JPX_SOT = 0x90
JPX_SOD = 0x93
JPX_EOC = 0xD9


class ImageUnchecked(ValueError):
    pass


def strip_jpeg(data: bytes) -> bytes:
    if data[:2] != b"\xff\xd8":
        raise ImageUnchecked("an embedded JPEG could not be read")
    parts: List[bytes] = [b"\xff\xd8"]
    pos, scanned = 2, False
    while True:
        marker, pos = _marker_at(data, pos)
        if marker == 0xD9:
            parts.append(b"\xff\xd9")
            return b"".join(parts)
        if 0xD0 <= marker <= 0xD7 or marker == 0x01:
            parts.append(bytes((0xFF, marker)))
            continue
        end = _segment_end(data, pos)
        if not _dropped(marker, data[pos + 4:end], scanned):
            parts.append(data[pos:end])
        pos = end
        if marker == 0xDA:
            scanned = True
            stop = _entropy_end(data, pos)
            parts.append(data[pos:stop])
            pos = stop


def _marker_at(data: bytes, pos: int) -> Tuple[int, int]:
    if pos + 2 > len(data) or data[pos] != 0xFF:
        raise ImageUnchecked("an embedded JPEG could not be read")
    while pos + 1 < len(data) and data[pos + 1] == 0xFF:
        pos += 1
    if pos + 2 > len(data):
        raise ImageUnchecked("an embedded JPEG ends early")
    marker = data[pos + 1]
    if marker in (0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
        return marker, pos + 2
    return marker, pos


def _segment_end(data: bytes, pos: int) -> int:
    if pos + 4 > len(data):
        raise ImageUnchecked("an embedded JPEG ends early")
    length = struct.unpack_from(">H", data, pos + 2)[0]
    end = pos + 2 + length
    if length < 2 or end > len(data):
        raise ImageUnchecked("an embedded JPEG could not be read")
    return end


def _entropy_end(data: bytes, pos: int) -> int:
    while True:
        found = data.find(b"\xff", pos)
        if found < 0 or found + 1 >= len(data):
            raise ImageUnchecked("an embedded JPEG ends early")
        follow = data[found + 1]
        if follow == 0 or 0xD0 <= follow <= 0xD7:
            pos = found + 2
            continue
        return found


def _dropped(marker: int, body: bytes, scanned: bool) -> bool:
    if marker == 0xFE:
        return True
    if 0xE0 <= marker <= 0xEF:
        if scanned:
            return True
        return marker not in JPEG_KEEP and not (marker == 0xE2 and body.startswith(JPEG_ICC))
    return False


def jpx_clean(data: bytes) -> bool:
    if data[:4] == b"\xff\x4f\xff\x51":
        return codestream_clean(data)
    if data[4:8] != b"jP  ":
        return False
    pos, coded = 0, False
    while pos < len(data):
        box = _box(data, pos)
        if box is None:
            return False
        kind, start, end = box
        if kind not in JPX_BOXES:
            return False
        if kind == b"jp2c":
            if not codestream_clean(data[start:end]):
                return False
            coded = True
        pos = end
    return coded


def _box(data: bytes, pos: int):
    if pos + 8 > len(data):
        return None
    size, kind = struct.unpack_from(">I4s", data, pos)
    head = 8
    if size == 1:
        if pos + 16 > len(data):
            return None
        size = struct.unpack_from(">Q", data, pos + 8)[0]
        head = 16
    elif size == 0:
        size = len(data) - pos
    if size < head or pos + size > len(data):
        return None
    return kind, pos + head, pos + size


def codestream_clean(data: bytes) -> bool:
    if data[:2] != b"\xff\x4f":
        return False
    pos = _header_clean(data, 2, JPX_SOT)
    while pos is not None and pos + 12 <= len(data):
        if data[pos + 1] == JPX_EOC:
            return True
        if data[pos + 1] != JPX_SOT:
            return False
        part = struct.unpack_from(">I", data, pos + 6)[0]
        if _header_clean(data, pos + 12, JPX_SOD) is None:
            return False
        if part == 0:
            return True
        if part < 14 or pos + part > len(data):
            return False
        pos += part
    return pos is not None and data[pos:pos + 2] == b"\xff\xd9"


def _header_clean(data: bytes, pos: int, stop: int):
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            return None
        marker = data[pos + 1]
        if marker == stop:
            return pos
        length = struct.unpack_from(">H", data, pos + 2)[0]
        if length < 2:
            return None
        pos += 2 + length
    return None
