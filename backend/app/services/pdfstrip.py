import io
import logging
import struct
from typing import Any, Iterator, List

from . import filestrip, zipsafe

logger = logging.getLogger(__name__)

DECODE_CAP = 256 * 1024 * 1024
MAX_OBJECTS = 200_000
DROPPED_KEYS = ("/Metadata", "/PieceInfo")
LOCATION_WORDS = ("gps", "latitude", "longitude", "location", "geo")
BILEVEL = {"/JBIG2Decode", "/CCITTFaxDecode"}
JPEG_KEEP = {0xE0, 0xEE}
JPEG_ICC = b"ICC_PROFILE\x00"
SNIFFED = ((b"\xff\xd8", ".jpg"), (b"\x89PNG", ".png"), (b"II*\x00", ".tif"), (b"MM\x00*", ".tif"), (b"%PDF-", ".pdf"))


class _Budget:
    def __init__(self) -> None:
        self.left = DECODE_CAP

    def take(self, size: int) -> None:
        self.left -= size
        if self.left < 0:
            raise filestrip.LocationRemains("a PDF expands past the size limit")


def clean_pdf(name: str, data: bytes, depth: int = 0) -> bytes:
    if len(data) > zipsafe.MEMBER_CAP:
        raise filestrip.LocationRemains(f"{name} is too large to check")
    if depth >= zipsafe.MAX_DEPTH:
        raise filestrip.LocationRemains(f"{name} nests files too deeply to check")
    try:
        clean = _rewrite(_open(data), depth)
        verify(clean)
    except filestrip.LocationRemains as exc:
        raise filestrip.LocationRemains(f"{name}: {exc}") from exc
    except Exception as exc:
        logger.info("pdf clean failed: %s", exc)
        raise filestrip.LocationRemains(f"{name}: this PDF could not be rewritten without its location") from exc
    return clean


def _open(data: bytes) -> Any:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        encrypted = reader.is_encrypted
    except Exception as exc:
        raise filestrip.LocationRemains("this PDF could not be read") from exc
    if encrypted:
        raise filestrip.LocationRemains("an encrypted PDF cannot be checked for a location")
    return reader


def _rewrite(reader: Any, depth: int) -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter(clone_from=reader)
    writer.metadata = None
    if len(writer._objects) > MAX_OBJECTS:
        raise filestrip.LocationRemains("this PDF holds too many objects to check")
    for obj in writer._objects:
        if obj is not None:
            _scrub(obj.get_object(), depth)
    writer.compress_identical_objects(remove_duplicates=False, remove_unreferenced=True)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _scrub(obj: Any, depth: int) -> None:
    from pypdf.generic import ArrayObject, DictionaryObject, StreamObject

    if isinstance(obj, DictionaryObject):
        for key in DROPPED_KEYS:
            if key in obj:
                del obj[key]
        for value in obj.values():
            if not _is_ref(value):
                _scrub(value, depth)
    elif isinstance(obj, ArrayObject):
        for value in obj:
            if not _is_ref(value):
                _scrub(value, depth)
    if isinstance(obj, StreamObject):
        _scrub_stream(obj, depth)


def _is_ref(value: Any) -> bool:
    from pypdf.generic import IndirectObject

    return isinstance(value, IndirectObject)


def _filters(obj: Any) -> List[str]:
    found = obj.get("/Filter")
    if found is None:
        return []
    found = found.get_object()
    if isinstance(found, list):
        return [str(item.get_object()) for item in found]
    return [str(found)]


def _scrub_stream(obj: Any, depth: int) -> None:
    filters = _filters(obj)
    if filters == ["/DCTDecode"]:
        obj._data = strip_jpeg(obj._data)
    elif obj.get("/Type") == "/EmbeddedFile":
        _scrub_attachment(obj, depth)


def _scrub_attachment(obj: Any, depth: int) -> None:
    data = obj.get_data()
    clean = filestrip.clean_member(_sniffed_name(data), data, depth + 1) if data else data
    for key in ("/Filter", "/DecodeParms", "/Params"):
        if key in obj:
            del obj[key]
    obj._data = clean


def _sniffed_name(data: bytes) -> str:
    for magic, ext in SNIFFED:
        if data.startswith(magic):
            return f"attachment{ext}"
    return "attachment"


def strip_jpeg(data: bytes) -> bytes:
    if data[:2] != b"\xff\xd8":
        raise filestrip.LocationRemains("an embedded JPEG could not be read")
    parts = [b"\xff\xd8"]
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            raise filestrip.LocationRemains("an embedded JPEG could not be read")
        marker = data[pos + 1]
        if marker == 0xFF:
            pos += 1
            continue
        length = struct.unpack_from(">H", data, pos + 2)[0]
        end = pos + 2 + length
        if length < 2 or end > len(data):
            raise filestrip.LocationRemains("an embedded JPEG could not be read")
        if marker == 0xDA:
            parts.append(_first_image(data, pos))
            return b"".join(parts)
        if not _dropped_segment(marker, data[pos + 4:end]):
            parts.append(data[pos:end])
        pos = end
    raise filestrip.LocationRemains("an embedded JPEG ends early")


def _dropped_segment(marker: int, body: bytes) -> bool:
    if marker == 0xFE:
        return True
    if 0xE0 <= marker <= 0xEF:
        return marker not in JPEG_KEEP and not (marker == 0xE2 and body.startswith(JPEG_ICC))
    return False


def _first_image(data: bytes, start: int) -> bytes:
    end = data.find(b"\xff\xd9", start)
    if end < 0:
        raise filestrip.LocationRemains("an embedded JPEG ends early")
    return data[start:end + 2]


def verify(data: bytes) -> None:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        raise filestrip.LocationRemains("the clean copy could not be checked")
    if "/Info" in reader.trailer:
        _check_info(reader.trailer["/Info"].get_object())
    if "/Metadata" in reader.trailer["/Root"]:
        raise filestrip.LocationRemains("the clean copy still carries XMP metadata")
    budget = _Budget()
    for obj in _all_objects(reader):
        _check(obj, budget)


def _check_info(info: Any) -> None:
    for key, value in info.items():
        if any(word in str(key).lower() for word in LOCATION_WORDS):
            raise filestrip.LocationRemains("the clean copy still names a location")
        if filestrip.text_located(str(value.get_object()).encode("utf-8", "ignore")):
            raise filestrip.LocationRemains("the clean copy still names a location")


def _all_objects(reader: Any) -> Iterator[Any]:
    from pypdf.generic import IndirectObject

    seen = 0
    numbers = {(num, gen) for gen, table in reader.xref.items() for num in table}
    numbers.update((num, 0) for num in reader.xref_objStm)
    for num, gen in sorted(numbers):
        seen += 1
        if seen > MAX_OBJECTS:
            raise filestrip.LocationRemains("the clean copy holds too many objects to check")
        yield IndirectObject(num, gen, reader).get_object()


def _check(obj: Any, budget: _Budget) -> None:
    from pypdf.generic import ArrayObject, DictionaryObject, StreamObject

    if isinstance(obj, DictionaryObject):
        for key, value in obj.items():
            if key == "/Metadata" or any(word in str(key).lower() for word in LOCATION_WORDS):
                raise filestrip.LocationRemains("the clean copy still carries metadata")
            if not _is_ref(value):
                _check(value, budget)
    elif isinstance(obj, ArrayObject):
        for value in obj:
            if not _is_ref(value):
                _check(value, budget)
    elif isinstance(obj, (str, bytes)):
        raw = obj if isinstance(obj, bytes) else obj.encode("utf-8", "ignore")
        if filestrip.text_located(raw):
            raise filestrip.LocationRemains("the clean copy still names a location")
    if isinstance(obj, StreamObject):
        _check_stream(obj, budget)


def _check_stream(obj: Any, budget: _Budget) -> None:
    filters = _filters(obj)
    raw = obj._data
    budget.take(len(raw))
    if obj.get("/Type") == "/Metadata" or obj.get("/Subtype") == "/XML":
        raise filestrip.LocationRemains("the clean copy still carries an XMP stream")
    if filters and filters[-1] in BILEVEL | {"/DCTDecode", "/JPXDecode"}:
        if len(filters) > 1:
            raise filestrip.LocationRemains("an image in the clean copy is encoded in a way formDAM cannot check")
        if filters == ["/DCTDecode"] and (filestrip.raster_located(raw) is not False or strip_jpeg(raw) != raw):
            raise filestrip.LocationRemains("an embedded JPEG still carries metadata")
        if filters == ["/JPXDecode"] and filestrip.text_located(raw):
            raise filestrip.LocationRemains("an embedded image still names a location")
        return
    plain = obj.get_data()
    budget.take(len(plain))
    if filestrip.text_located(plain):
        raise filestrip.LocationRemains("the clean copy still names a location")
    if plain[:2] == b"\xff\xd8" and filestrip.raster_located(plain) is not False:
        raise filestrip.LocationRemains("an embedded JPEG still carries a location")
