import io
import math
import re
from typing import Any, Dict, FrozenSet, List, Optional

from . import filestrip

DECODE_CAP = 256 * 1024 * 1024
MAX_OBJECTS = 200_000
MAX_PIXELS = 64 * 1024 * 1024
NAME_TOKEN = re.compile(rb"/([^\s/\[\]()<>{}%]+)")
RESOURCE_KEYS = ("/Font", "/XObject", "/ColorSpace", "/Pattern", "/Shading", "/ExtGState")
RAW_FILTERS = {"/FlateDecode", "/Fl", "/LZWDecode", "/LZW", "/RunLengthDecode", "/RL", "/ASCII85Decode", "/A85",
               "/ASCIIHexDecode", "/AHx"}
CODED_FILTERS = {"/DCTDecode", "/DCT", "/JPXDecode"}
DEVICE_BY_N = {1: "/DeviceGray", 3: "/DeviceRGB", 4: "/DeviceCMYK"}
COMPONENTS = {"/DeviceGray": 1, "/G": 1, "/DeviceRGB": 3, "/RGB": 3, "/DeviceCMYK": 4, "/CMYK": 4}
SAMPLE_MODES = {(1, 1): "1", (1, 8): "L", (3, 8): "RGB", (4, 8): "CMYK"}
FONT_PROGRAMS = {
    "/FontFile": (b"%!",),
    "/FontFile2": (b"\x00\x01\x00\x00", b"true"),
    "/FontFile3": (b"\x01\x00", b"OTTO", b"\x00\x01\x00\x00"),
}
EMBEDDED_MARKS = (b"Exif\x00\x00", b"\x89PNG\r\n\x1a\n", b"PK\x03\x04", b"%PDF-", b"ftyp", b"RIFF", b"GIF87a", b"GIF89a",
                  b"II*\x00\x08\x00\x00\x00", b"MM\x00*\x00\x00\x00\x08", b"\x00\x00\x00\x0cjP  ", b"8BPS",
                  b"<x:xmpmeta", b"<?xpacket", b"\xff\x4f\xff\x51")


def _keys(*names: str) -> FrozenSet[str]:
    return frozenset(f"/{name}" for name in names)


FONT = _keys("Type", "Subtype", "BaseFont", "FirstChar", "LastChar", "Widths", "FontDescriptor", "Encoding",
             "DescendantFonts", "CIDSystemInfo", "DW", "W", "DW2", "W2", "FontBBox", "FontMatrix", "CharProcs",
             "Resources", "Name")
DESCRIPTOR = _keys("Type", "FontName", "FontFamily", "FontStretch", "FontWeight", "Flags", "FontBBox", "ItalicAngle",
                   "Ascent", "Descent", "Leading", "CapHeight", "XHeight", "StemV", "StemH", "AvgWidth", "MaxWidth",
                   "MissingWidth", "FontFile", "FontFile2", "FontFile3", "CharSet", "Style", "Lang", "FD")
FONT_PROGRAM = _keys("Length1", "Length2", "Length3", "Subtype")
FORM = _keys("Type", "Subtype", "BBox", "Matrix", "Resources", "Group", "FormType")
PATTERN = _keys("Type", "PatternType", "PaintType", "TilingType", "BBox", "XStep", "YStep", "Resources", "Matrix",
                "Shading", "ExtGState")
SHADING = _keys("ShadingType", "ColorSpace", "Background", "BBox", "AntiAlias", "Coords", "Domain", "Function", "Extend",
                "Matrix")
FUNCTION = _keys("FunctionType", "Domain", "Range", "C0", "C1", "N", "Functions", "Bounds", "Encode")
IMAGE = _keys("Type", "Subtype", "Width", "Height", "ColorSpace", "BitsPerComponent", "ImageMask", "Mask", "Decode",
              "Interpolate", "SMask", "Intent")
PLAIN = _keys("Type", "LW", "LC", "LJ", "ML", "D", "RI", "OP", "op", "OPM", "Font", "FL", "SM", "SA", "BM", "SMask", "CA",
              "ca", "AIS", "TK", "S", "G", "BC", "CS", "I", "K", "BaseEncoding", "Differences", "Registry", "Ordering",
              "Supplement", "WhitePoint", "BlackPoint", "Gamma", "Matrix", "Range")


class Copier:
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

    def content(self, data: bytes) -> bytes:
        from pypdf.generic import ContentStream, DecodedStreamObject

        self.take(len(data))
        holder = DecodedStreamObject()
        holder.set_data(data)
        if any(operator == b"INLINE IMAGE" for _operands, operator in ContentStream(holder, None).operations):
            raise refused("a page draws an inline image")
        sniff(data)
        return data

    def resources(self, resources: Any, content: bytes) -> Any:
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
                    kept[NameObject(name)] = self.copy(group.raw_get(name))
            out[NameObject(key)] = kept
        out[NameObject("/ProcSet")] = ArrayObject([NameObject(n) for n in ("/PDF", "/Text", "/ImageB", "/ImageC", "/ImageI")])
        return out

    def copy(self, value: Any, role: Optional[str] = None) -> Any:
        from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NullObject, StreamObject

        if isinstance(value, IndirectObject):
            key = (value.idnum, value.generation)
            if key not in self.memo:
                slot = self.writer._add_object(NullObject())
                self.memo[key] = slot
                self.take(0)
                self.writer._replace_object(slot, self.copy(value.get_object(), role))
            return self.memo[key]
        if isinstance(value, StreamObject):
            return self.stream(value, role)
        if isinstance(value, DictionaryObject):
            return self.dictionary(value, role)
        if isinstance(value, ArrayObject):
            return self.array(value)
        return fresh(value)

    def dictionary(self, value: Any, role: Optional[str] = None, skip: FrozenSet[str] = frozenset()) -> Any:
        from pypdf.generic import DictionaryObject, NameObject

        if role == "charprocs":
            return self.glyphs(value)
        allowed = _allowed(value, role)
        out = DictionaryObject()
        for key in value:
            if key in allowed and key not in skip:
                out[NameObject(key)] = self.copy(value.raw_get(key), _child_role(value, key, role))
        return out

    def glyphs(self, value: Any) -> Any:
        from pypdf.generic import DictionaryObject, NameObject, StreamObject

        out = DictionaryObject()
        for key in value:
            target = value.raw_get(key)
            if not isinstance(target.get_object(), StreamObject):
                raise refused("a Type 3 font has a glyph that is not a content stream")
            out[NameObject(str(key))] = self.copy(target, "content")
        return out

    def array(self, value: Any) -> Any:
        from pypdf.generic import ArrayObject, NameObject

        head = value[0].get_object() if value else None
        if head == "/ICCBased":
            return NameObject(DEVICE_BY_N.get(int(value[1].get_object().get("/N", 3)), "/DeviceRGB"))
        if head == "/Indexed":
            return self.indexed(value)
        return ArrayObject(self.copy(item) for item in value)

    def indexed(self, value: Any) -> Any:
        from pypdf.generic import ArrayObject, ByteStringObject, NameObject, NumberObject, StreamObject, TextStringObject

        if len(value) != 4:
            raise refused("an indexed colour space is malformed")
        top = value[2].get_object()
        if isinstance(top, bool) or not isinstance(top, int) or not 0 <= int(top) <= 255:
            raise refused("an indexed colour space has an impossible size")
        comps = _components(value[1])
        lookup = value[3].get_object()
        if isinstance(lookup, StreamObject):
            table = lookup.get_data()
        elif isinstance(lookup, TextStringObject):
            table = lookup.original_bytes
        else:
            table = bytes(lookup)
        if comps == 0 or len(table) < (int(top) + 1) * comps:
            raise refused("an indexed colour space has a table that does not fit it")
        table = table[:(int(top) + 1) * comps]
        sniff(table)
        return ArrayObject([NameObject("/Indexed"), self.copy(value[1]), NumberObject(int(top)), ByteStringObject(table)])

    def stream(self, value: Any, role: Optional[str]) -> Any:
        from pypdf.generic import NameObject

        if role != "content" and value.get("/Subtype") == "/Image":
            return self.image(value)
        if role in FONT_PROGRAMS:
            data = value.get_data()
            self.take(len(data))
            if not data.startswith(FONT_PROGRAMS[role]):
                raise refused("a font program is not a font")
            sniff(data)
            return new_stream(self.dictionary(value, "font-program"), data)
        if role == "content" or value.get("/Subtype") == "/Form" or value.get("/PatternType") == 1:
            data = self.content(value.get_data())
            fields = self.dictionary(value, "form", frozenset({"/Resources"}))
            if "/Resources" in value:
                fields[NameObject("/Resources")] = self.resources(value["/Resources"].get_object(), data)
            return new_stream(fields, data)
        raise refused("this PDF holds a stream formDAM cannot rebuild")

    def image(self, value: Any) -> Any:
        width, height = int(value.get("/Width", 0)), int(value.get("/Height", 0))
        if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
            raise refused("an image in this PDF is too large or has no size")
        found = filters(value)
        if not set(found) <= RAW_FILTERS | CODED_FILTERS or (set(found) & CODED_FILTERS and len(found) > 1):
            raise refused("an image in this PDF is encoded in a way formDAM cannot rebuild")
        self.take(width * height * 4)
        if set(found) & CODED_FILTERS:
            return self.recode(value, width, height)
        return self.samples(value, width, height)

    def samples(self, value: Any, width: int, height: int) -> Any:
        from PIL import Image

        mask = bool(value.get("/ImageMask", False))
        depth = 1 if mask else int(value.get("/BitsPerComponent", 8))
        comps = 1 if mask else _components(value.get("/ColorSpace"))
        mode = SAMPLE_MODES.get((comps, depth))
        data = value.get_data()
        if mode is None or len(data) != height * math.ceil(width * comps * depth / 8):
            raise refused("an image's samples do not match its size")
        fresh = Image.frombytes(mode, (width, height), data).tobytes()
        sniff(fresh)
        return new_stream(self.dictionary(value, "image"), fresh)

    def recode(self, value: Any, width: int, height: int) -> Any:
        from PIL import Image
        from pypdf.generic import NameObject, NumberObject, StreamObject

        decode = value.get("/Decode")
        if decode is not None and [float(x) for x in decode] != [0.0, 1.0] * (len(decode) // 2):
            raise refused("an image in this PDF uses a decode range formDAM cannot rebuild")
        with Image.open(io.BytesIO(value._data)) as img:
            if img.size != (width, height):
                raise refused("an image in this PDF does not match its stated size")
            img.load()
            pixels = img.convert("L" if img.mode in ("L", "1", "I", "I;16") else "RGB")
        fresh = io.BytesIO()
        pixels.save(fresh, "JPEG", quality=95)
        stream = StreamObject()
        stream.update(self.dictionary(value, "image", frozenset({"/ColorSpace", "/Decode", "/Mask", "/BitsPerComponent"})))
        stream[NameObject("/ColorSpace")] = NameObject("/DeviceGray" if pixels.mode == "L" else "/DeviceRGB")
        stream[NameObject("/BitsPerComponent")] = NumberObject(8)
        stream[NameObject("/Filter")] = NameObject("/DCTDecode")
        stream._data = fresh.getvalue()
        sniff(stream._data)
        return stream


def _allowed(value: Any, role: Optional[str]) -> FrozenSet[str]:
    if role == "font-program":
        return FONT_PROGRAM
    if role == "image" or value.get("/Subtype") == "/Image":
        return IMAGE
    if role == "form" or value.get("/Subtype") == "/Form":
        return PATTERN | FORM if "/PatternType" in value else FORM
    kind = value.get("/Type")
    if kind == "/Font":
        return FONT
    if kind == "/FontDescriptor":
        return DESCRIPTOR
    if "/PatternType" in value:
        return PATTERN
    if "/ShadingType" in value:
        return SHADING
    if "/FunctionType" in value:
        return FUNCTION
    return PLAIN


def _child_role(value: Any, key: str, role: Optional[str]) -> Optional[str]:
    if key in FONT_PROGRAMS and value.get("/Type") == "/FontDescriptor":
        return key
    if key == "/CharProcs" and value.get("/Type") == "/Font":
        return "charprocs"
    return None


def _components(space: Any) -> int:
    space = space.get_object() if space is not None else None
    if isinstance(space, list) and space:
        if space[0] == "/ICCBased":
            return int(space[1].get_object().get("/N", 0))
        if space[0] == "/Indexed":
            return 1
        return 0
    return COMPONENTS.get(str(space), 0)


def fresh(value: Any) -> Any:
    from pypdf.generic import (BooleanObject, ByteStringObject, FloatObject, NameObject, NullObject, NumberObject,
                               TextStringObject)

    if isinstance(value, BooleanObject):
        return BooleanObject(bool(value.value))
    if isinstance(value, NameObject):
        return NameObject(str(value))
    if isinstance(value, NumberObject):
        return NumberObject(int(value))
    if isinstance(value, FloatObject):
        return FloatObject(float(value))
    if isinstance(value, NullObject):
        return NullObject()
    if isinstance(value, ByteStringObject):
        sniff(bytes(value))
        return ByteStringObject(bytes(value))
    if isinstance(value, TextStringObject):
        sniff(str(value).encode("utf-8", "ignore"))
        return TextStringObject(str(value))
    raise refused("this PDF holds an object formDAM cannot rebuild")


def filters(value: Any) -> List[str]:
    found = value.get("/Filter")
    if found is None:
        return []
    found = found.get_object()
    return [str(item) for item in found] if isinstance(found, list) else [str(found)]


def new_stream(fields: Any, data: bytes) -> Any:
    from pypdf.generic import DecodedStreamObject, NameObject

    stream = DecodedStreamObject()
    for key, item in dict(fields).items():
        stream[NameObject(key)] = item
    stream.set_data(data)
    return stream.flate_encode()


def sniff(data: bytes) -> None:
    if filestrip.text_located(data) or any(mark in data for mark in EMBEDDED_MARKS):
        raise refused("this PDF carries a location, photo metadata or an embedded file")


def refused(reason: str) -> filestrip.LocationRemains:
    return filestrip.LocationRemains(reason)
