import re
import wave
from typing import Any, Dict, Optional

from . import mediainfo

TAG_KEYS = {
    "title": ("title",),
    "artist": ("artist", "album_artist", "albumartist", "performer", "composer"),
    "album": ("album",),
    "genre": ("genre",),
    "track": ("track", "tracknumber", "trck"),
    "date": ("date", "year", "tyer", "tdrc", "originaldate", "creation_time"),
}
LOCATION_KEYS = ("com.apple.quicktime.location.iso6709", "location", "location-eng", "\u00a9xyz", "xyz")
YEAR_RE = re.compile(r"(1[89]\d\d|2[01]\d\d)")
TEXT_LIMIT = 300


def _int(value: Any) -> Optional[int]:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _text(value: Any) -> str:
    return str(value or "").strip()[:TEXT_LIMIT]


def _tags(data: Dict[str, Any], stream: Dict[str, Any]) -> Dict[str, str]:
    merged: Dict[str, str] = {}
    for source in ((data.get("format") or {}).get("tags") or {}, stream.get("tags") or {}):
        for key, value in source.items():
            merged.setdefault(str(key).lower(), _text(value))
    return merged


def _pick(tags: Dict[str, str], field: str) -> str:
    for key in TAG_KEYS[field]:
        if tags.get(key):
            return tags[key]
    return ""


def location_of(tags: Dict[str, str]) -> Dict[str, float]:
    from .exifmeta import ISO6709

    for key in LOCATION_KEYS:
        match = ISO6709.match((tags.get(key) or "").strip())
        if not match:
            continue
        lat, lon = float(match.group(1)), float(match.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            found = {"lat": lat, "lon": lon}
            if match.group(3):
                found["alt"] = float(match.group(3))
            return found
    return {}


def year_of(text: str) -> Optional[int]:
    match = YEAR_RE.search(text or "")
    return int(match.group(1)) if match else None


def _bit_depth(stream: Dict[str, Any]) -> Optional[int]:
    depth = _int(stream.get("bits_per_raw_sample")) or _int(stream.get("bits_per_sample"))
    if depth:
        return depth
    match = re.search(r"(\d+)", str(stream.get("sample_fmt") or ""))
    codec = str(stream.get("codec_name") or "")
    return int(match.group(1)) if match and codec.startswith("pcm_") else None


def from_probe(data: Dict[str, Any]) -> Dict[str, Any]:
    stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    tags = _tags(data, stream)
    fmt = data.get("format") or {}
    covers = [s for s in data.get("streams", []) if s.get("codec_type") == "video"]
    out: Dict[str, Any] = {
        "duration": _float(fmt.get("duration")) or _float(stream.get("duration")),
        "codec": _text(stream.get("codec_name")).lower(),
        "sample_rate": _int(stream.get("sample_rate")),
        "channels": _int(stream.get("channels")),
        "bit_depth": _bit_depth(stream),
        "bitrate": _int(stream.get("bit_rate")) or _int(fmt.get("bit_rate")),
        "title": _pick(tags, "title"),
        "artist": _pick(tags, "artist"),
        "album": _pick(tags, "album"),
        "genre": _pick(tags, "genre"),
        "track": _pick(tags, "track"),
        "year": year_of(_pick(tags, "date")),
        "has_cover": bool(covers),
    }
    out.update(location_of(tags))
    every = {f"Tag {key}": value for key, value in sorted(tags.items()) if value and len(key) < 64}
    every.update({k: v for k, v in (("Codec", out["codec"]), ("Sample rate", out["sample_rate"]),
                                   ("Channels", out["channels"]), ("Bit depth", out["bit_depth"]),
                                   ("Bitrate", out["bitrate"])) if v})
    out["all"] = every
    return out


def _float(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def wave_fields(path: str) -> Dict[str, Any]:
    try:
        with wave.open(path, "rb") as handle:
            rate, frames = handle.getframerate(), handle.getnframes()
            channels, width = handle.getnchannels(), handle.getsampwidth()
    except (wave.Error, EOFError, OSError):
        return {}
    if not rate:
        return {}
    bits = width * 8
    return {"duration": frames / rate, "codec": f"pcm_s{bits}le" if bits > 8 else "pcm_u8", "sample_rate": rate,
            "channels": channels, "bit_depth": bits, "bitrate": rate * channels * bits, "has_cover": False,
            "all": {"Sample rate": rate, "Channels": channels, "Bit depth": bits}}


def read_audio(path: str) -> Dict[str, Any]:
    data = mediainfo.probe(path)
    found = from_probe(data) if data is not None else wave_fields(path)
    return {k: v for k, v in found.items() if v not in (None, "")}
