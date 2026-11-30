import base64
import binascii
import io
import json
import zipfile
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from PIL import Image

from . import cards, formapps
from .assetkinds import Extract

MANIFEST_NAMES = ("manifest.json", "form-manifest.json")
PREVIEW_NAMES = ("preview.png", "preview.webp", "preview.jpg", "preview.jpeg")
MAX_MANIFEST = 1024 * 1024
MAX_PREVIEW = 32 * 1024 * 1024
MAX_JSON_PROJECT = 64 * 1024 * 1024
COUNT_KEYS = ("pages", "frames", "scenes", "slides", "sheets", "tracks", "layers", "clips")


def _stamp(value: Any) -> Optional[float]:
    if isinstance(value, (int, float)) and value > 0:
        return float(value)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def _image(data: Optional[bytes]) -> Optional[Image.Image]:
    if not data:
        return None
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            return img.convert("RGBA" if "A" in img.getbands() else "RGB")
    except Exception:
        return None


def _data_url(value: Any) -> Optional[bytes]:
    if not isinstance(value, str) or not value.startswith("data:image/") or "," not in value:
        return None
    head, body = value.split(",", 1)
    if ";base64" not in head or len(body) > MAX_PREVIEW * 4 // 3 + 4:
        return None
    try:
        return base64.b64decode(body, validate=False)
    except (binascii.Error, ValueError):
        return None


def _member(archive: zipfile.ZipFile, names: Tuple[str, ...], cap: int) -> Optional[bytes]:
    from . import zipsafe

    budget = zipsafe.Budget(total_cap=cap, member_cap=cap)
    lower = {info.filename.lower(): info for info in zipsafe.members(archive, zipsafe.Budget())}
    for name in names:
        info = lower.get(name)
        if info is not None:
            try:
                return zipsafe.read_member(archive, info, budget)
            except zipsafe.ArchiveTooLarge:
                return None
    return None


def read_convention(path: str) -> Tuple[Dict[str, Any], Optional[Image.Image]]:
    if zipfile.is_zipfile(path):
        try:
            with zipfile.ZipFile(path) as archive:
                raw = _member(archive, MANIFEST_NAMES, MAX_MANIFEST)
                preview = _image(_member(archive, PREVIEW_NAMES, MAX_PREVIEW))
        except (zipfile.BadZipFile, OSError, KeyError, ValueError):
            return {}, None
        try:
            manifest = json.loads(raw) if raw else {}
        except ValueError:
            manifest = {}
        return (manifest if isinstance(manifest, dict) else {}), preview
    return _json_convention(path)


def _json_convention(path: str) -> Tuple[Dict[str, Any], Optional[Image.Image]]:
    try:
        with open(path, "rb") as handle:
            head = handle.read(1)
            if head not in (b"{", b" ", b"\n", b"\r", b"\t"):
                return {}, None
            body = head + handle.read(MAX_JSON_PROJECT)
        data = json.loads(body)
    except (OSError, ValueError):
        return {}, None
    if not isinstance(data, dict):
        return {}, None
    manifest = data.get("manifest") if isinstance(data.get("manifest"), dict) else {}
    return manifest, _image(_data_url(data.get("preview") or manifest.get("preview")))


def summarise(manifest: Dict[str, Any]) -> Dict[str, Any]:
    counts = {key: int(manifest[key]) for key in COUNT_KEYS
              if isinstance(manifest.get(key), (int, float)) and not isinstance(manifest.get(key), bool) and manifest[key] >= 0}
    nested = manifest.get("count") if isinstance(manifest.get("count"), dict) else {}
    for key, value in nested.items():
        if key in COUNT_KEYS and isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
            counts.setdefault(key, int(value))
    out: Dict[str, Any] = {"counts": counts}
    for key in ("app", "format_version", "title"):
        value = manifest.get(key)
        if isinstance(value, (str, int, float)) and not isinstance(value, bool):
            out[key] = str(value)[:200] if isinstance(value, str) else value
    for key in ("created", "modified"):
        stamp = _stamp(manifest.get(key))
        if stamp is not None:
            out[key] = stamp
    return out


def extract(path: str, row: Dict[str, Any]) -> Extract:
    app = formapps.registry().get(row.get("app_id") or "") or formapps.app_for_name(row.get("name") or "") or {}
    app_name = app.get("name") or "Form app"
    manifest, preview = read_convention(path)
    info = summarise(manifest)
    counts = info.get("counts", {})
    pages = next((counts[key] for key in COUNT_KEYS if key in counts), None)
    meta = {**info, "app_name": app_name, "app_id": app.get("id") or row.get("app_id"),
            "has_manifest": bool(manifest), "preview": "embedded" if preview is not None else "app_icon"}
    image = preview if preview is not None else cards.app_icon(app_name, str(app.get("id") or app_name))
    return Extract(meta=meta, pages=pages, title=info.get("title"), created_ts=info.get("created"),
                   preview=image)
