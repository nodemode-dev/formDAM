import io
import logging
from typing import Any

from . import filestrip, pdfcopy, zipsafe

logger = logging.getLogger(__name__)

PAGE_KEYS = ("/CropBox", "/BleedBox", "/TrimBox", "/ArtBox", "/Rotate", "/UserUnit", "/Group")
LOCATION_WORDS = ("gps", "latitude", "longitude", "location", "geo")
OUTPUT_FILTERS = (["/FlateDecode"], ["/DCTDecode"])


def clean_pdf(name: str, data: bytes) -> bytes:
    if len(data) > zipsafe.MEMBER_CAP:
        raise filestrip.LocationRemains(f"{name} is too large to check")
    try:
        reader = _open(data)
    except filestrip.LocationRemains as exc:
        raise filestrip.LocationRemains(f"{name}: {exc}") from exc
    try:
        clean = _rebuild(reader)
        verify(clean)
    except filestrip.LocationRemains as exc:
        raise filestrip.FlattenAvailable(f"{name}: {exc}") from exc
    except Exception as exc:
        logger.info("pdf clean failed: %s", exc)
        raise filestrip.FlattenAvailable(f"{name}: this PDF could not be rebuilt without its location") from exc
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
    copier = pdfcopy.Copier(writer)
    for source in reader.pages:
        _copy_page(copier, source)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _copy_page(copier: pdfcopy.Copier, source: Any) -> None:
    from pypdf.generic import NameObject

    box = source.mediabox
    page = copier.writer.add_blank_page(float(box.width), float(box.height))
    page[NameObject("/MediaBox")] = copier.copy(source.mediabox)
    for key in PAGE_KEYS:
        if key in source:
            page[NameObject(key)] = copier.copy(source.raw_get(key))
    contents = source.get_contents()
    content = copier.content(contents.get_data() if contents is not None else b"")
    page[NameObject("/Contents")] = copier.writer._add_object(pdfcopy.new_stream({}, content))
    resources = source.get("/Resources")
    if resources is not None:
        page[NameObject("/Resources")] = copier.resources(resources.get_object(), content)


def verify(data: bytes) -> None:
    from pypdf import PdfReader
    from pypdf.generic import IndirectObject

    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted or "/Info" in reader.trailer or set(reader.trailer["/Root"]) != {"/Type", "/Pages"}:
        raise filestrip.LocationRemains("the clean copy could not be checked")
    numbers = {(num, gen) for gen, table in reader.xref.items() for num in table}
    numbers.update((num, 0) for num in reader.xref_objStm)
    if len(numbers) > pdfcopy.MAX_OBJECTS:
        raise filestrip.LocationRemains("the clean copy holds too many objects to check")
    for num, gen in sorted(numbers):
        _check(IndirectObject(num, gen, reader).get_object())


def _check(obj: Any) -> None:
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, StreamObject

    if isinstance(obj, DictionaryObject):
        for key, value in obj.items():
            if any(word in str(key).lower() for word in LOCATION_WORDS):
                raise filestrip.LocationRemains("the clean copy still names a location")
            if not isinstance(value, IndirectObject):
                _check(value)
    elif isinstance(obj, ArrayObject):
        for value in obj:
            if not isinstance(value, IndirectObject):
                _check(value)
    elif isinstance(obj, (str, bytes)):
        pdfcopy.sniff(obj if isinstance(obj, bytes) else obj.encode("utf-8", "ignore"))
    if isinstance(obj, StreamObject):
        _check_stream(obj)


def _check_stream(obj: Any) -> None:
    found = pdfcopy.filters(obj)
    if found not in OUTPUT_FILTERS:
        raise filestrip.LocationRemains("the clean copy holds a stream formDAM did not write")
    if found == ["/DCTDecode"]:
        if obj.get("/Subtype") != "/Image" or filestrip.raster_located(obj._data) is not False:
            raise filestrip.LocationRemains("an image in the clean copy still carries a location")
        pdfcopy.sniff(obj._data)
        return
    pdfcopy.sniff(obj.get_data())
