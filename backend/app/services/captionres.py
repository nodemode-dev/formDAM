import os
import re
from typing import Any, Dict, List, Optional, Tuple

from . import cards
from .assetkinds import Extract

STAMP = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")
ARROW = re.compile(r"^\s*(\S+)\s+-->\s+(\S+)")
TAG = re.compile(r"<[^>]+>|\{\\[^}]*\}")
LANG_IN_NAME = re.compile(r"\.([a-z]{2,3}(?:-[A-Za-z]{2,4})?)\.(?:srt|vtt)$", re.IGNORECASE)
MAX_CUES = 5000
MAX_BYTES = 16 * 1024 * 1024


def seconds(stamp: str) -> Optional[float]:
    match = STAMP.fullmatch(stamp.strip())
    if not match:
        return None
    hours, minutes, secs, millis = match.groups()
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(secs) + int(millis.ljust(3, "0")) / 1000


def parse(text: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    body = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    header: Dict[str, Any] = {}
    blocks = re.split(r"\n\s*\n", body)
    if blocks and blocks[0].startswith("WEBVTT"):
        for line in blocks[0].splitlines()[1:]:
            if ":" in line:
                key, value = line.split(":", 1)
                header[key.strip().lower()] = value.strip()
        blocks = blocks[1:]
        header["format"] = "WebVTT"
    else:
        header["format"] = "SubRip"
    cues: List[Dict[str, Any]] = []
    for block in blocks:
        lines = [ln for ln in block.split("\n") if ln.strip()]
        timing = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if timing is None or lines[0].startswith(("NOTE", "STYLE", "REGION")):
            continue
        match = ARROW.match(lines[timing])
        start, end = (seconds(match.group(1)), seconds(match.group(2))) if match else (None, None)
        if start is None or end is None:
            continue
        cue_text = TAG.sub("", "\n".join(lines[timing + 1:])).strip()
        cues.append({"start": round(start, 3), "end": round(end, 3), "text": cue_text})
        if len(cues) >= MAX_CUES:
            break
    return cues, header


def clock(value: float) -> str:
    minutes, secs = divmod(int(value), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def extract(path: str, row: Dict[str, Any]) -> Extract:
    with open(path, "rb") as handle:
        raw = handle.read(MAX_BYTES)
    cues, header = parse(raw.decode("utf-8", "replace"))
    if not cues:
        return Extract(meta={"error": "No timed cues in this file", "format": header.get("format")})
    name = row.get("name") or os.path.basename(path)
    found = LANG_IN_NAME.search(name)
    language = header.get("language") or (found.group(1) if found else None)
    meta = {"format": header["format"], "cues": len(cues), "duration": cues[-1]["end"], "language": language,
            "words": sum(len(c["text"].split()) for c in cues)}
    lines = "\n".join(f"{clock(c['start'])}  {c['text']}" for c in cues[:24])
    return Extract(meta=meta, text=" ".join(c["text"] for c in cues), duration=cues[-1]["end"],
                   pages=len(cues), preview=cards.text_page(lines, f"{header['format']} · {len(cues)} cues"),
                   extras={"cues": cues})
