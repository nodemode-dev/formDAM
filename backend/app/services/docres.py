import csv
import html
import io
import logging
import os
import re
import threading
import zipfile
from typing import Any, Dict, List, Optional, Tuple, Union

from PIL import Image, ImageDraw

from . import cards, zipsafe
from .assetkinds import Extract

logger = logging.getLogger(__name__)
_PDF_LOCK = threading.RLock()

MAX_TEXT = 200_000
MAX_TEXT_PAGES = 300
MAX_PLAIN = 32 * 1024 * 1024
PAGE_LONG = 1024
XML_CAP = 64 * 1024 * 1024
TABLE_ROWS, TABLE_COLS = 18, 7
PART_HEAD = 2 * 1024 * 1024
CELL_SHOWN = 200
TAG = re.compile(r"<[^>]+>")
W_TEXT = re.compile(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>")
A_TEXT = re.compile(r"<a:t(?:\s[^>]*)?>([^<]*)</a:t>")
CONTENT = re.compile(r"<Content>([^<]*)</Content>")
PARA_END = re.compile(r"</w:p>|</a:p>|<Br\s*/>")
CORE = re.compile(r"<(dc:title|dc:creator|cp:lastModifiedBy|dc:subject)>([^<]*)</\1>")
APP = re.compile(r"<(Pages|Words|Slides|Application)>([^<]*)</\1>")
SLIDE = re.compile(r"^ppt/slides/slide(\d+)\.xml$")
SHEET_NAME = re.compile(r'<sheet\b[^>]*\bname="([^"]*)"')
RTF_GROUP_SKIP = re.compile(r"\{\\\*[^{}]*\}|\{\\(?:fonttbl|colortbl|stylesheet|info|pict)[^{}]*(?:\{[^{}]*\}[^{}]*)*\}")
RTF_HEX = re.compile(r"\\'([0-9a-fA-F]{2})")
RTF_UNI = re.compile(r"\\u(-?\d+)\??")
RTF_WORD = re.compile(r"\\[a-zA-Z]+-?\d* ?|\\[^a-zA-Z]")


def _text(raw: str) -> str:
    return html.unescape(raw)


def _cap(text: str) -> str:
    return text[:MAX_TEXT]


class _Zip:
    def __init__(self, path: str):
        self.archive = zipfile.ZipFile(path)
        self.budget = zipsafe.Budget(total_cap=XML_CAP * 4, member_cap=XML_CAP)
        try:
            self.names = {info.filename: info for info in zipsafe.members(self.archive, self.budget)}
        except Exception:
            self.archive.close()
            raise

    def read(self, name: str) -> Optional[str]:
        from . import safexml

        info = self.names.get(name)
        if info is None:
            return None
        try:
            body = safexml.check_prolog(zipsafe.read_member(self.archive, info, self.budget))
        except safexml.UnsafeXml:
            return ""
        return body.decode("utf-8", "replace")

    def head(self, name: str, limit: int = PART_HEAD) -> bytes:
        info = self.names.get(name)
        if info is None:
            return b""
        out = bytearray()
        with self.archive.open(info) as handle:
            while len(out) < limit:
                block = handle.read(min(1 << 16, limit - len(out)))
                if not block:
                    break
                out += block
        return bytes(out)

    def raw(self, name: str) -> Optional[bytes]:
        info = self.names.get(name)
        return zipsafe.read_member(self.archive, info, self.budget) if info is not None else None

    def close(self) -> None:
        self.archive.close()


def _props(z: _Zip) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in CORE.findall(z.read("docProps/core.xml") or ""):
        out[{"dc:title": "title", "dc:creator": "author", "cp:lastModifiedBy": "modified_by", "dc:subject": "subject"}[key]] = _text(value)[:300]
    for key, value in APP.findall(z.read("docProps/app.xml") or ""):
        out[key.lower()] = int(value) if value.isdigit() else _text(value)[:120]
    return out


def _thumbnail(z: _Zip) -> Optional[Image.Image]:
    for name in ("docProps/thumbnail.jpeg", "docProps/thumbnail.jpg", "docProps/thumbnail.png"):
        data = z.raw(name)
        if data:
            try:
                with Image.open(io.BytesIO(data)) as img:
                    img.load()
                    return img.convert("RGB")
            except Exception:
                return None
    return None


def _paragraphs(xml: str, pattern: re.Pattern) -> str:
    parts = PARA_END.split(xml)
    return "\n".join(t for t in ("".join(_text(m) for m in pattern.findall(p)) for p in parts) if t.strip())


def docx(path: str, row: Dict[str, Any]) -> Extract:
    z = _Zip(path)
    try:
        props = _props(z)
        text = _paragraphs(z.read("word/document.xml") or "", W_TEXT)
        thumb = _thumbnail(z)
    finally:
        z.close()
    meta = {"format": "Word document", **props}
    preview = thumb or cards.text_page(text, props.get("title") or row.get("name", ""))
    return Extract(meta=meta, pages=props.get("pages") if isinstance(props.get("pages"), int) else None,
                   title=props.get("title") or None, text=_cap(text), preview=preview)


def pptx(path: str, row: Dict[str, Any]) -> Extract:
    z = _Zip(path)
    try:
        props = _props(z)
        slides = sorted((int(m.group(1)), n) for n in z.names for m in [SLIDE.match(n)] if m)
        texts = [_paragraphs(z.read(name) or "", A_TEXT) for _, name in slides[:MAX_TEXT_PAGES]]
        thumb = _thumbnail(z)
    finally:
        z.close()
    count = len(slides) or (props.get("slides") if isinstance(props.get("slides"), int) else None)
    meta = {"format": "PowerPoint presentation", **props, "slides": count}
    first = texts[0] if texts else ""
    preview = thumb or cards.text_page(first, props.get("title") or row.get("name", ""))
    return Extract(meta=meta, pages=count, title=props.get("title") or None, text=_cap("\n\n".join(texts)), preview=preview)


def _column(letters: str) -> int:
    value = 0
    for ch in letters:
        value = value * 26 + ord(ch) - 64
    return value - 1


def _local(tag: str) -> str:
    return tag.rsplit(":", 1)[-1].rsplit("}", 1)[-1]


def _events(data: bytes):
    from . import safexml

    try:
        yield from safexml.events(data)
    except safexml.UnsafeXml:
        return


def sheet_cells(data: bytes) -> List[Tuple[int, int, str, str]]:
    cells: List[Tuple[int, int, str, str]] = []
    ref, kind, value, inline = None, "", "", []
    for event, elem in _events(data):
        name = _local(elem.tag)
        if event == "start" and name == "c":
            ref, kind, value, inline = elem.get("r"), elem.get("t") or "", "", []
        elif event == "end" and name == "v":
            value = elem.text or ""
        elif event == "end" and name == "t":
            inline.append(elem.text or "")
        elif event == "end" and name == "c" and ref:
            match = re.match(r"([A-Z]+)(\d+)$", ref)
            if match:
                row = int(match.group(2)) - 1
                if row >= TABLE_ROWS:
                    break
                cells.append((row, _column(match.group(1)), kind, value if value or kind != "inlineStr" else "".join(inline)))
    return cells


def shared_strings(data: bytes, needed: Optional[set] = None) -> List[str]:
    out: List[str] = []
    parts: List[str] = []
    top = max(needed) if needed else None
    for event, elem in _events(data):
        name = _local(elem.tag)
        if event == "start" and name == "si":
            parts = []
        elif event == "end" and name == "t":
            parts.append(elem.text or "")
        elif event == "end" and name == "si":
            out.append("".join(parts)[:CELL_SHOWN * 5])
            if top is not None and len(out) > top:
                break
    return out


def _sheet_grid(cells: List[Tuple[int, int, str, str]], shared: List[str]) -> List[List[str]]:
    grid = [["" for _ in range(TABLE_COLS)] for _ in range(TABLE_ROWS)]
    for row, col, kind, value in cells:
        if row >= TABLE_ROWS or col >= TABLE_COLS:
            continue
        if kind == "s" and value.isdigit():
            idx = int(value)
            grid[row][col] = shared[idx] if idx < len(shared) else ""
        else:
            grid[row][col] = value
    return grid


def _fit(draw: ImageDraw.ImageDraw, text: str, face, width: float) -> str:
    text = text[:CELL_SHOWN]
    if draw.textlength(text, font=face) <= width:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(text[:mid], font=face) <= width:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo]


def table_image(grid: List[List[str]], size: int = PAGE_LONG) -> Image.Image:
    width, height = size, int(size * 0.62)
    canvas = Image.new("RGB", (width, height), cards.PAGE_BG)
    draw = ImageDraw.Draw(canvas)
    rows = max(1, len(grid))
    cols = max(1, max((len(r) for r in grid), default=1))
    cell_w, cell_h = width / cols, height / rows
    face = cards.font(max(10, int(cell_h * 0.45)))
    for r, line in enumerate(grid):
        if r == 0:
            draw.rectangle([0, 0, width, cell_h], fill=(228, 222, 208))
        for c, value in enumerate(line):
            x, y = c * cell_w, r * cell_h
            draw.rectangle([x, y, x + cell_w, y + cell_h], outline=(205, 198, 184))
            text = _fit(draw, value, face, cell_w - 8)
            draw.text((x + 4, y + cell_h * 0.2), text, font=face, fill=cards.PAGE_INK)
    return canvas


def xlsx(path: str, row: Dict[str, Any]) -> Extract:
    z = _Zip(path)
    try:
        props = _props(z)
        sheets = [_text(n) for n in SHEET_NAME.findall(z.head("xl/workbook.xml").decode("utf-8", "replace"))]
        cells = sheet_cells(z.head("xl/worksheets/sheet1.xml"))
        strings_part = z.head("xl/sharedStrings.xml")
    finally:
        z.close()
    needed = {int(v) for _r, _c, kind, v in cells if kind == "s" and v.isdigit()}
    shown = shared_strings(strings_part, needed) if needed else []
    words = shared_strings(strings_part)
    meta = {"format": "Excel workbook", **props, "sheets": len(sheets), "sheet_names": sheets[:50]}
    return Extract(meta=meta, pages=len(sheets) or None, title=props.get("title") or None,
                   text=_cap(" ".join(sheets + words)), preview=table_image(_sheet_grid(cells, shown)))


def _whole_utf8(raw: bytes) -> bytes:
    cut = len(raw)
    while cut > max(0, len(raw) - 4) and raw[cut - 1] & 0xC0 == 0x80:
        cut -= 1
    if cut > 0 and raw[cut - 1] >= 0xC0:
        cut -= 1
    return raw[:cut]


def _read_text(path: str) -> str:
    with open(path, "rb") as handle:
        raw = handle.read(MAX_PLAIN)
    if len(raw) == MAX_PLAIN:
        raw = _whole_utf8(raw)
    for codec in ("utf-8-sig", "utf-16"):
        try:
            if codec == "utf-16" and raw[:2] not in (b"\xff\xfe", b"\xfe\xff"):
                continue
            return raw.decode(codec)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def delimited(path: str, row: Dict[str, Any]) -> Extract:
    text = _read_text(path)
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel_tab if path.lower().endswith(".tsv") else csv.excel
    try:
        rows = list(csv.reader(io.StringIO(text), dialect))
    except csv.Error:
        return plain(path, row)
    columns = max((len(r) for r in rows), default=0)
    grid = [r[:TABLE_COLS] + [""] * (TABLE_COLS - len(r[:TABLE_COLS])) for r in rows[:TABLE_ROWS]]
    meta = {"format": "CSV", "rows": len(rows), "columns": columns, "header": rows[0][:30] if rows else []}
    return Extract(meta=meta, text=_cap(text), preview=table_image(grid) if grid else None)


def plain(path: str, row: Dict[str, Any]) -> Extract:
    text = _read_text(path)
    markdown = path.lower().endswith((".md", ".markdown"))
    heading = next((ln.lstrip("# ").strip() for ln in text.splitlines() if ln.startswith("#")), "") if markdown else ""
    meta = {"format": "Markdown" if markdown else "Text", "lines": text.count("\n") + (1 if text else 0),
            "words": len(text.split())}
    shown = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE) if markdown else text
    return Extract(meta=meta, title=heading or None, text=_cap(text), preview=cards.text_page(shown, heading))


def rtf_text(raw: str) -> str:
    body = RTF_GROUP_SKIP.sub("", raw)
    body = RTF_UNI.sub(lambda m: chr(int(m.group(1)) % 65536), body)
    body = RTF_HEX.sub(lambda m: bytes([int(m.group(1), 16)]).decode("cp1252", "replace"), body)
    body = re.sub(r"\\par[d]?\b ?|\\line\b ?", "\n", body)
    body = RTF_WORD.sub("", body)
    return body.replace("{", "").replace("}", "").strip()


def rtf(path: str, row: Dict[str, Any]) -> Extract:
    text = rtf_text(_read_text(path))
    meta = {"format": "Rich Text", "words": len(text.split())}
    return Extract(meta=meta, text=_cap(text), preview=cards.text_page(text))


def idml(path: str, row: Dict[str, Any]) -> Extract:
    z = _Zip(path)
    try:
        stories = sorted(n for n in z.names if n.startswith("Stories/") and n.endswith(".xml"))
        text = "\n".join(_paragraphs(z.read(n) or "", CONTENT) for n in stories[:2000])
        spreads = [n for n in z.names if n.startswith("Spreads/") and n.endswith(".xml")]
        pages = sum((z.read(n) or "").count("<Page ") for n in spreads[:2000])
    finally:
        z.close()
    meta = {"format": "InDesign markup (IDML)", "spreads": len(spreads), "pages": pages, "stories": len(stories)}
    return Extract(meta=meta, pages=pages or None, text=_cap(text), preview=cards.text_page(text, row.get("name", "")))


def _pdf(src: Union[str, bytes]):
    import pypdfium2 as pdfium

    return pdfium.PdfDocument(src)


def render_page(src: Union[str, bytes], index: int, long_side: int = PAGE_LONG) -> Optional[Image.Image]:
    with _PDF_LOCK:
        return _render_page(src, index, long_side)


def _render_page(src: Union[str, bytes], index: int, long_side: int) -> Optional[Image.Image]:
    doc = _pdf(src)
    try:
        if index < 0 or index >= len(doc):
            return None
        page = doc[index]
        width, height = page.get_size()
        scale = long_side / max(width, height, 1)
        bitmap = page.render(scale=scale)
        return bitmap.to_pil().convert("RGB")
    finally:
        doc.close()


def pdf(path: str, row: Dict[str, Any]) -> Extract:
    with _PDF_LOCK:
        return _pdf_extract(path)


def page_count(src: Union[str, bytes]) -> int:
    with _PDF_LOCK:
        doc = _pdf(src)
        try:
            return len(doc)
        finally:
            doc.close()


def _pdf_extract(path: str) -> Extract:
    try:
        doc = _pdf(path)
    except Exception as exc:
        logger.info("pdf open failed: %s", exc)
        return Extract(meta={"format": "PDF", "error": "This PDF could not be opened (it may need a password)"})
    try:
        count = len(doc)
        info = {k.lower(): str(v)[:300] for k, v in doc.get_metadata_dict(skip_empty=True).items()
                if k in ("Title", "Author", "Subject", "Creator", "Producer")}
        texts: List[str] = []
        total = 0
        for index in range(min(count, MAX_TEXT_PAGES)):
            page_text = doc[index].get_textpage().get_text_range()
            texts.append(page_text)
            total += len(page_text)
            if total > MAX_TEXT:
                break
        version = doc.get_version()
    finally:
        doc.close()
    preview = _render_page(path, 0, PAGE_LONG) if count else None
    meta = {"format": "PDF", "version": f"{version / 10:.1f}" if version else "", **info}
    return Extract(meta=meta, pages=count, title=info.get("title") or None, text=_cap("\n".join(texts)), preview=preview)


HANDLERS = {
    "pdf": pdf, "docx": docx, "pptx": pptx, "xlsx": xlsx, "csv": delimited, "tsv": delimited,
    "md": plain, "markdown": plain, "txt": plain, "rtf": rtf, "idml": idml,
}


def extract(path: str, row: Dict[str, Any]) -> Extract:
    handler = HANDLERS.get((row.get("subkind") or os.path.splitext(path)[1].lstrip(".")).lower())
    if handler is None:
        return Extract(meta={"error": "No reader for this document type"})
    try:
        return handler(path, row)
    except (zipfile.BadZipFile, zipsafe.ArchiveTooLarge, KeyError) as exc:
        return Extract(meta={"error": f"This document could not be read ({exc})"})
