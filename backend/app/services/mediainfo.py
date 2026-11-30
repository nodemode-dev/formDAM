import json
import os
import subprocess
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

from PIL import ExifTags, Image, ImageOps

from ..dedup.visual import ffprobe_path

_EXIF_DTO = next((k for k, v in ExifTags.TAGS.items() if v == "DateTimeOriginal"), 36867)
_EXIF_DT = next((k for k, v in ExifTags.TAGS.items() if v == "DateTime"), 306)


def image_meta(path: str) -> Tuple[Optional[int], Optional[int], Optional[float]]:
    try:
        with Image.open(path) as img:
            transposed = ImageOps.exif_transpose(img)
            width, height = transposed.size
            exif_ts = None
            try:
                exif = img.getexif()
                raw = exif.get(_EXIF_DTO) or exif.get(_EXIF_DT)
                if raw:
                    exif_ts = datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S").timestamp()
            except Exception:
                exif_ts = None
            return width, height, exif_ts
    except Exception:
        return None, None, None


def probe(path: str) -> Optional[Dict[str, Any]]:
    binary = ffprobe_path()
    if not binary:
        return None
    try:
        raw = subprocess.run(
            [binary, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
            capture_output=True, timeout=20, check=True,
        ).stdout
        data = json.loads(raw or b"{}")
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def is_cover(stream: Dict[str, Any]) -> bool:
    return bool((stream.get("disposition") or {}).get("attached_pic"))


def picture_stream(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and not is_cover(stream):
            return stream
    return None


def has_audio_stream(data: Dict[str, Any]) -> bool:
    return any(stream.get("codec_type") == "audio" for stream in data.get("streams", []))


def _duration(data: Dict[str, Any]) -> Optional[float]:
    try:
        return float((data.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        return None


def _created(data: Dict[str, Any]) -> Optional[float]:
    tag = ((data.get("format") or {}).get("tags") or {}).get("creation_time")
    if not tag:
        return None
    try:
        return datetime.fromisoformat(str(tag).replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except ValueError:
        return None


def video_meta(path: str) -> Tuple[Optional[int], Optional[int], Optional[float], Optional[float]]:
    data = probe(path)
    if data is None:
        return None, None, None, None
    stream = picture_stream(data) or {}
    return stream.get("width"), stream.get("height"), _duration(data), _created(data)


def sound_only(path: str) -> bool:
    data = probe(path)
    return data is not None and picture_stream(data) is None and has_audio_stream(data)


def audio_meta(path: str) -> Tuple[Optional[float], Optional[float]]:
    data = probe(path)
    if data is not None:
        return _duration(data), _created(data)
    from . import audiometa

    return audiometa.wave_fields(path).get("duration"), None


def fs_created(path: str) -> Tuple[float, str]:
    st = os.stat(path)
    birth = getattr(st, "st_birthtime", None)
    if birth:
        return float(birth), "birthtime"
    return float(st.st_mtime), "mtime"
