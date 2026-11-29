import io
import logging
import re
from typing import Any, Dict, List, Optional, Set

from . import filestrip, zipsafe

logger = logging.getLogger(__name__)

DECODE_CAP = 256 * 1024 * 1024
MAX_OBJECTS = 200_000
MAX_PIXELS = 64 * 1024 * 1024
PAGE_KEYS = ("/CropBox", "/BleedBox", "/TrimBox", "/ArtBox", "/Rotate", "/UserUnit", "/Group")
RESOURCE_KEYS = ("/Font", "/XObject", "/ColorSpace", "/Pattern", "/Shading", "/ExtGState")
PROC_SET = ("/PDF", "/Text", "/ImageB", "/ImageC", "/ImageI")
DROPPED_KEYS = {"/Metadata", "/PieceInfo", "/AF", "/EF", "/EmbeddedFiles", "/JS", "/JavaScript", "/AA", "/A",
                "/OpenAction", "/URI", "/Annots", "/Parent", "/OC", "/OPI", "/Measure", "/PtData", "/VP", "/StructParent",
                "/StructParents", "/Properties", "/Names", "/Dests", "/Outlines", "/LastModified", "/AcroForm"}
STREAM_KEYS = {"/Length", "/Filter", "/DecodeParms", "/F", "/FFilter", "/FDecodeParms", "/DL"}
RAW_FILTERS = {"/FlateDecode", "/Fl", "/LZWDecode", "/LZW", "/RunLengthDecode", "/RL", "/ASCII85Decode", "/A85",
               "/ASCIIHexDecode", "/AHx"}
CODED_FILTERS = {"/DCTDecode", "/DCT", "/JPXDecode"}
LOCATION_WORDS = ("gps", "latitude", "longitude", "location", "geo")
DEVICE_BY_N = {1: "/DeviceGray", 3: "/DeviceRGB", 4: "/DeviceCMYK"}
CONTAINER_MAGIC = (b"\xff\xd8", b"\x89PNG", b"II*\x00", b"MM\x00*", b"PK\x03\x04", b"%PDF-", b"RIFF", b"GIF8",
                   b"\x00\x00\x00\x0cjP  ", b"\xff\x4f\xff\x51")
METADATA_MARKS = (b"Exif\x00", b"<x:xmpmeta", b"<?xpacket")
NAME_TOKEN = re.compile(rb"/([^\s/\[\]()<>{}%]+)")


class _Copier:
    def __init__(self, writer: Any) -> None:
        self.writer = writer
        self.memo: Dict[Any, Any] = {}
        self.left = DECODE_CAP

    def take(self, size: int) -> None:
        self.left -= size
        if self.left < 0:
            raise filestrip.LocationRemains("a PDF expands past the size limit")
        if len(self.memo) > MAX_OBJECTS:
            raise filestrip.LocationRemains("this PDF holds too many objects to check")


def clean_pdf(name: str, data: bytes) -> bytes:
    if len(data) > zipsafe.MEMBER_CAP:
        raise filestrip.LocationRemains(f"{name} is too large to check")
    try:
        clean = _rebuild(_open(data))
        verify(clean)
    except filestrip.LocationRemains as exc:
        raise filestrip.LocationRemains(f"{name}: {exc}") from exc
    except Exception as exc:
        logger.info("pdf clean failed: %s", exc)
        raise filestrip.LocationRemains(f"{name}: this PDF could not be rebuilt without its location") from exc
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


def _rebuild(reader: Any) -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.metadata = None
    copier = _Copier(writer)
    for source in reader.pages:
        _copy_page(copier, source)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _copy_page(copier: _Copier, source: Any) -> None:
    from pypdf.generic import NameObject

    box = source.mediabox
    page = copier.writer.add_blank_page(float(box.width), float(box.height))
    page[NameObject("/MediaBox")] = _copy(copier, source.mediabox)
    for key in PAGE_KEYS:
        if key in source:
            page[NameObject(key)] = _copy(copier, source.raw_get(key))
    contents = source.get_contents()
    content = contents.get_data() if contents is not None else b""
    copier.take(len(content))
    page[NameObject("/Contents")] = copier.writer._add_object(_new_stream({}, content))
    resources = source.get("/Resources")
    if resources is not None:
        page[NameObject("/Resources")] = _copy_resources(copier, resources.get_object(), content)


def _copy_resources(copier: _Copier, resources: Any, content: bytes) -> Any:
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject

    used = {b"/" + token for token in NAME_TOKEN.findall(content)}
    out = DictionaryObject()
    for key in RESOURCE_KEYS:
        group = resources.get(key)
        group = group.get_object() if group is not None else None
        if not isinstance(group, DictionaryObject):
            continue
        kept = DictionaryObject()
        for name in group:
            if str(name).encode("latin-1", "replace") in used:
                kept[NameObject(name)] = _copy(copier, group.raw_get(name))
        out[NameObject(key)] = kept
    out[NameObject("/ProcSet")] = ArrayObject([NameObject(name) for name in PROC_SET])
    return out


def _copy(copier: _Copier, value: Any) -> Any:
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NullObject, StreamObject

    if isinstance(value, IndirectObject):
        key = (value.idnum, value.generation)
        if key not in copier.memo:
            slot = copier.writer._add_object(NullObject())
            copier.memo[key] = slot
            copier.take(0)
            copier.writer._replace_object(slot, _copy(copier, value.get_object()))
        return copier.memo[key]
    if isinstance(value, StreamObject):
        return _copy_stream(copier, value)
    if isinstance(value, DictionaryObject):
        return _copy_dict(copier, value)
    if isinstance(value, ArrayObject):
        return _copy_array(copier, value)
    return value


def _copy_dict(copier: _Copier, value: Any, skip: Optional[Set[str]] = None) -> Any:
    from pypdf.generic import DictionaryObject, NameObject

    out = DictionaryObject()
    for key in value:
        if key not in DROPPED_KEYS and not (skip and key in skip):
            out[NameObject(key)] = _copy(copier, value.raw_get(key))
    return out


def _copy_array(copier: _Copier, value: Any) -> Any:
    from pypdf.generic import ArrayObject, NameObject

    if value and value[0] == "/ICCBased":
        profile = value[1].get_object()
        return NameObject(DEVICE_BY_N.get(int(profile.get("/N", 3)), "/DeviceRGB"))
    return ArrayObject(_copy(copier, item) for item in value)


def _copy_stream(copier: _Copier, value: Any) -> Any:
    from pypdf.generic import NameObject

    if value.get("/Subtype") == "/Image":
        return _copy_image(copier, value)
    data = value.get_data()
    copier.take(len(data))
    fields = _copy_dict(copier, value, STREAM_KEYS | {"/Resources"})
    if "/Resources" in value:
        fields[NameObject("/Resources")] = _copy_resources(copier, value["/Resources"].get_object(), data)
    return _new_stream(fields, data)


def _new_stream(fields: Any, data: bytes) -> Any:
    from pypdf.generic import DecodedStreamObject, NameObject

    stream = DecodedStreamObject()
    for key, item in dict(fields).items():
        stream[NameObject(key)] = item
    stream.set_data(data)
    return stream.flate_encode()


def _filters(value: Any) -> List[str]:
    found = value.get("/Filter")
    if found is None:
        return []
    found = found.get_object()
    return [str(item) for item in found] if isinstance(found, list) else [str(found)]


def _copy_image(copier: _Copier, value: Any) -> Any:
    width, height = int(value.get("/Width", 0)), int(value.get("/Height", 0))
    if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
        raise filestrip.LocationRemains("an image in this PDF is too large or has no size")
    filters = set(_filters(value))
    if not filters <= RAW_FILTERS | CODED_FILTERS or (filters & CODED_FILTERS and len(filters) > 1):
        raise filestrip.LocationRemains("an image in this PDF is encoded in a way formDAM cannot rebuild")
    if filters & CODED_FILTERS:
        return _recode_image(copier, value, width, height)
    data = value.get_data()
    copier.take(len(data))
    return _new_stream(_copy_dict(copier, value, STREAM_KEYS), data)


def _recode_image(copier: _Copier, value: Any, width: int, height: int) -> Any:
    from PIL import Image
    from pypdf.generic import NameObject, NumberObject, StreamObject

    decode = value.get("/Decode")
    if decode is not None and [float(x) for x in decode] != [0.0, 1.0] * (len(decode) // 2):
        raise filestrip.LocationRemains("an image in this PDF uses a decode range formDAM cannot rebuild")
    copier.take(width * height * 4)
    with Image.open(io.BytesIO(value._data)) as img:
        if img.size != (width, height):
            raise filestrip.LocationRemains("an image in this PDF does not match its stated size")
        img.load()
        pixels = img.convert("L" if img.mode in ("L", "1", "I", "I;16") else "RGB")
    fresh = io.BytesIO()
    pixels.save(fresh, "JPEG", quality=95)
    stream = StreamObject()
    stream.update(_copy_dict(copier, value, STREAM_KEYS | {"/ColorSpace", "/Decode", "/Mask", "/BitsPerComponent"}))
    stream[NameObject("/ColorSpace")] = NameObject("/DeviceGray" if pixels.mode == "L" else "/DeviceRGB")
    stream[NameObject("/BitsPerComponent")] = NumberObject(8)
    stream[NameObject("/Filter")] = NameObject("/DCTDecode")
    stream._data = fresh.getvalue()
    return stream


def verify(data: bytes) -> None:
    from pypdf import PdfReader
    from pypdf.generic import IndirectObject

    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted or "/Info" in reader.trailer:
        raise filestrip.LocationRemains("the clean copy could not be checked")
    numbers = {(num, gen) for gen, table in reader.xref.items() for num in table}
    numbers.update((num, 0) for num in reader.xref_objStm)
    if len(numbers) > MAX_OBJECTS:
        raise filestrip.LocationRemains("the clean copy holds too many objects to check")
    for num, gen in sorted(numbers):
        _check(IndirectObject(num, gen, reader).get_object())


def _check(obj: Any) -> None:
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, StreamObject

    if isinstance(obj, DictionaryObject):
        for key, value in obj.items():
            if key in DROPPED_KEYS - {"/Parent"} or any(word in str(key).lower() for word in LOCATION_WORDS):
                raise filestrip.LocationRemains("the clean copy still carries metadata")
            if not isinstance(value, IndirectObject):
                _check(value)
    elif isinstance(obj, ArrayObject):
        for value in obj:
            if not isinstance(value, IndirectObject):
                _check(value)
    elif isinstance(obj, (str, bytes)):
        _check_bytes(obj if isinstance(obj, bytes) else obj.encode("utf-8", "ignore"))
    if isinstance(obj, StreamObject):
        _check_stream(obj)


def _check_stream(obj: Any) -> None:
    image = obj.get("/Subtype") == "/Image"
    if _filters(obj) == ["/DCTDecode"]:
        if not image or filestrip.raster_located(obj._data) is not False:
            raise filestrip.LocationRemains("an image in the clean copy still carries a location")
        _check_bytes(obj._data, image=True)
        return
    _check_bytes(obj.get_data(), image=image)


def _check_bytes(data: bytes, image: bool = False) -> None:
    if filestrip.text_located(data) or any(mark in data for mark in METADATA_MARKS):
        raise filestrip.LocationRemains("the clean copy still carries a location or photo metadata")
    if not image and (data.startswith(CONTAINER_MAGIC) or data[4:8] == b"ftyp"):
        raise filestrip.LocationRemains("the clean copy carries an embedded file formDAM cannot check")
