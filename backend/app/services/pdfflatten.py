import io
import logging
from typing import List, Tuple

from . import filestrip, pdfstrip, zipsafe

logger = logging.getLogger(__name__)

DPI = 150
MAX_SIDE = 4000
MAX_PAGES = 500
MAX_PIXELS = 400 * 1024 * 1024
JPEG_QUALITY = 88


def flatten(name: str, data: bytes) -> bytes:
    if len(data) > zipsafe.MEMBER_CAP:
        raise filestrip.LocationRemains(f"{name} is too large to flatten")
    try:
        pages = _render(data)
        flat = _image_pdf(pages)
        pdfstrip.verify(flat)
    except filestrip.LocationRemains as exc:
        raise filestrip.LocationRemains(f"{name}: {exc}") from exc
    except Exception as exc:
        logger.info("pdf flatten failed: %s", exc)
        raise filestrip.LocationRemains(f"{name}: this PDF could not be flattened to images") from exc
    return flat


def _render(data: bytes) -> List[Tuple[bytes, float, float, int, int]]:
    from .docres import _PDF_LOCK, _pdf

    out: List[Tuple[bytes, float, float, int, int]] = []
    budget = MAX_PIXELS
    with _PDF_LOCK:
        doc = _pdf(data)
        try:
            if len(doc) > MAX_PAGES:
                raise filestrip.LocationRemains(f"this PDF has more than {MAX_PAGES} pages to flatten")
            for index in range(len(doc)):
                page = doc[index]
                width, height = page.get_size()
                scale = min(DPI / 72, MAX_SIDE / max(width, height, 1))
                bitmap = page.render(scale=scale)
                image = bitmap.to_pil().convert("RGB")
                budget -= image.width * image.height
                if budget < 0:
                    raise filestrip.LocationRemains("this PDF is too large to flatten")
                encoded = io.BytesIO()
                image.save(encoded, "JPEG", quality=JPEG_QUALITY)
                out.append((encoded.getvalue(), float(width), float(height), image.width, image.height))
        finally:
            doc.close()
    if not out:
        raise filestrip.LocationRemains("this PDF has no pages to flatten")
    return out


def _image_pdf(pages: List[Tuple[bytes, float, float, int, int]]) -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject, StreamObject

    writer = PdfWriter()
    writer.metadata = None
    for jpeg, width, height, px_w, px_h in pages:
        page = writer.add_blank_page(width, height)
        image = StreamObject()
        image.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
                      NameObject("/Width"): NumberObject(px_w), NameObject("/Height"): NumberObject(px_h),
                      NameObject("/ColorSpace"): NameObject("/DeviceRGB"), NameObject("/BitsPerComponent"): NumberObject(8),
                      NameObject("/Filter"): NameObject("/DCTDecode")})
        image._data = jpeg
        content = DecodedStreamObject()
        content.set_data(f"q {width:.3f} 0 0 {height:.3f} 0 0 cm /Im0 Do Q".encode())
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): writer._add_object(image)})})
        page[NameObject("/Contents")] = writer._add_object(content.flate_encode())
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
