import io
import logging
from typing import Any, Iterator, List, Set, Tuple

from . import filestrip, pdfimages, zipsafe

logger = logging.getLogger(__name__)

DECODE_CAP = 256 * 1024 * 1024
MAX_OBJECTS = 200_000
DROPPED_KEYS = ("/Metadata", "/PieceInfo", "/AF", "/EF", "/EmbeddedFiles")
LOCATION_WORDS = ("gps", "latitude", "longitude", "location", "geo")
BILEVEL = {"/JBIG2Decode", "/CCITTFaxDecode"}
IMAGE_FILTERS = BILEVEL | {"/DCTDecode", "/JPXDecode"}
FONT_KEYS = ("/FontFile", "/FontFile2", "/FontFile3", "/ToUnicode")
CONTAINER_MAGIC = (b"\xff\xd8", b"\x89PNG", b"II*\x00", b"MM\x00*", b"PK\x03\x04", b"%PDF-", b"RIFF", b"GIF8",
                   b"\x00\x00\x00\x0cjP  ", b"\xff\x4f\xff\x51")


class _Budget:
    def __init__(self) -> None:
        self.left = DECODE_CAP

    def take(self, size: int) -> None:
        self.left -= size
        if self.left < 0:
            raise filestrip.LocationRemains("a PDF expands past the size limit")


def clean_pdf(name: str, data: bytes) -> bytes:
    if len(data) > zipsafe.MEMBER_CAP:
        raise filestrip.LocationRemains(f"{name} is too large to check")
    try:
        clean = _rewrite(_open(data))
        verify(clean)
    except filestrip.LocationRemains as exc:
        raise filestrip.LocationRemains(f"{name}: {exc}") from exc
    except Exception as exc:
        logger.info("pdf clean failed: %s", exc)
        raise filestrip.LocationRemains(f"{name}: this PDF could not be rewritten without its location") from exc
    return clean


def fully_checked(data: bytes) -> bool:
    try:
        return verify(data)
    except Exception:
        return False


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


def _rewrite(reader: Any) -> bytes:
    from pypdf import PdfWriter

    writer = PdfWriter(clone_from=reader)
    writer.metadata = None
    if len(writer._objects) > MAX_OBJECTS:
        raise filestrip.LocationRemains("this PDF holds too many objects to check")
    for obj in writer._objects:
        if obj is not None:
            _scrub(obj.get_object())
    writer.compress_identical_objects(remove_duplicates=False, remove_unreferenced=True)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _scrub(obj: Any) -> None:
    from pypdf.generic import ArrayObject, DictionaryObject, StreamObject

    if isinstance(obj, DictionaryObject):
        for key in DROPPED_KEYS:
            if key in obj:
                del obj[key]
        if "/Annots" in obj:
            _drop_attachment_notes(obj)
        for value in obj.values():
            if not _is_ref(value):
                _scrub(value)
    elif isinstance(obj, ArrayObject):
        for value in obj:
            if not _is_ref(value):
                _scrub(value)
    if isinstance(obj, StreamObject) and _filters(obj) == ["/DCTDecode"]:
        obj._data = _jpeg(obj._data)


def _drop_attachment_notes(page: Any) -> None:
    from pypdf.generic import ArrayObject, NameObject

    notes = page["/Annots"]
    if not isinstance(notes, ArrayObject):
        return
    kept = ArrayObject(note for note in notes if note.get_object().get("/Subtype") != "/FileAttachment")
    page[NameObject("/Annots")] = kept


def _jpeg(data: bytes) -> bytes:
    try:
        return pdfimages.strip_jpeg(data)
    except pdfimages.ImageUnchecked as exc:
        raise filestrip.LocationRemains(str(exc)) from exc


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


def verify(data: bytes) -> bool:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        raise filestrip.LocationRemains("the clean copy could not be checked")
    if "/Info" in reader.trailer:
        _check_info(reader.trailer["/Info"].get_object())
    objects = list(_all_objects(reader))
    known = _known_streams(objects)
    budget = _Budget()
    covered = True
    for num, obj in objects:
        covered = _check(obj, budget, num in known) and covered
    return covered


def _check_info(info: Any) -> None:
    for key, value in info.items():
        if any(word in str(key).lower() for word in LOCATION_WORDS):
            raise filestrip.LocationRemains("the clean copy still names a location")
        if filestrip.text_located(str(value.get_object()).encode("utf-8", "ignore")):
            raise filestrip.LocationRemains("the clean copy still names a location")


def _all_objects(reader: Any) -> Iterator[Tuple[int, Any]]:
    from pypdf.generic import IndirectObject

    numbers = {(num, gen) for gen, table in reader.xref.items() for num in table}
    numbers.update((num, 0) for num in reader.xref_objStm)
    if len(numbers) > MAX_OBJECTS:
        raise filestrip.LocationRemains("the clean copy holds too many objects to check")
    for num, gen in sorted(numbers):
        yield num, IndirectObject(num, gen, reader).get_object()


def _known_streams(objects: List[Tuple[int, Any]]) -> Set[int]:
    from pypdf.generic import ArrayObject, DictionaryObject

    known: Set[int] = set()
    for _num, obj in objects:
        if not isinstance(obj, DictionaryObject):
            continue
        keys = [key for key in FONT_KEYS if key in obj]
        if obj.get("/Type") == "/Page" and "/Contents" in obj:
            keys.append("/Contents")
        for key in keys:
            value = obj.raw_get(key)
            listed = value.get_object() if _is_ref(value) else value
            known.update(item.idnum for item in (listed if isinstance(listed, ArrayObject) else [value]) if _is_ref(item))
    return known


def _check(obj: Any, budget: _Budget, known: bool) -> bool:
    from pypdf.generic import ArrayObject, DictionaryObject, StreamObject

    if isinstance(obj, DictionaryObject):
        for key, value in obj.items():
            if key in DROPPED_KEYS or any(word in str(key).lower() for word in LOCATION_WORDS):
                raise filestrip.LocationRemains("the clean copy still carries metadata or an attachment")
            if not _is_ref(value):
                _check(value, budget, False)
        if obj.get("/Subtype") == "/FileAttachment" or obj.get("/Type") == "/EmbeddedFile":
            raise filestrip.LocationRemains("the clean copy still carries an attachment")
    elif isinstance(obj, ArrayObject):
        for value in obj:
            if not _is_ref(value):
                _check(value, budget, False)
    elif isinstance(obj, (str, bytes)):
        raw = obj if isinstance(obj, bytes) else obj.encode("utf-8", "ignore")
        if filestrip.text_located(raw):
            raise filestrip.LocationRemains("the clean copy still names a location")
    if isinstance(obj, StreamObject):
        return _check_stream(obj, budget, known)
    return True


def _check_stream(obj: Any, budget: _Budget, known: bool) -> bool:
    filters = _filters(obj)
    raw = obj._data
    budget.take(len(raw))
    if obj.get("/Type") == "/Metadata" or obj.get("/Subtype") == "/XML":
        raise filestrip.LocationRemains("the clean copy still carries an XMP stream")
    image = obj.get("/Subtype") == "/Image"
    if filters and filters[-1] in IMAGE_FILTERS:
        return _check_coded_image(obj, filters, raw, image)
    plain = obj.get_data()
    budget.take(len(plain))
    if filestrip.text_located(plain):
        raise filestrip.LocationRemains("the clean copy still names a location")
    if not image and (plain.startswith(CONTAINER_MAGIC) or plain[4:8] == b"ftyp"):
        raise filestrip.LocationRemains("the clean copy carries an embedded file formDAM cannot check")
    drawn = obj.get("/Subtype") == "/Form" or "/PatternType" in obj or "/ShadingType" in obj or obj.get("/Type") == "/CMap"
    return known or image or drawn or plain[36:40] == b"acsp"


def _check_coded_image(obj: Any, filters: List[str], raw: bytes, image: bool) -> bool:
    if len(filters) > 1 or not image:
        raise filestrip.LocationRemains("an image in the clean copy is encoded in a way formDAM cannot check")
    if filters == ["/DCTDecode"]:
        if filestrip.raster_located(raw) is not False or _jpeg(raw) != raw:
            raise filestrip.LocationRemains("an embedded JPEG still carries metadata")
        return True
    if filters == ["/JPXDecode"]:
        if not pdfimages.jpx_clean(raw) or filestrip.text_located(raw):
            raise filestrip.LocationRemains("an embedded JPEG 2000 image carries metadata or cannot be read")
        return False
    return True
