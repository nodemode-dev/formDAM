import io
import json
import math
import os
import secrets
import subprocess
import threading
import wave
from typing import BinaryIO, Iterable, List, Optional, Union

import numpy as np
from PIL import Image, ImageDraw

from ..dedup.visual import ffmpeg_path

PEAKS = 1000
WAVE_VER = 1
DECODE_RATE = 8000
READ_CHUNK = 1 << 16
MAX_FOUND = 200_000
DECODE_TIMEOUT = 600
MIN_DECODED = 0.5
BACKGROUND = (24, 22, 18)
BAR = (226, 214, 190)
MIDLINE = (90, 84, 74)


def cache_path(media_id: int) -> str:
    from .thumbs import thumb_folder

    return os.path.join(thumb_folder(), f"{media_id}_wave_v{WAVE_VER}.json")


def pool(values: Iterable[float], buckets: int) -> List[float]:
    data = [float(v) for v in values]
    if buckets <= 0 or not data:
        return []
    if len(data) == buckets:
        return data
    out = []
    for i in range(buckets):
        lo = int(i * len(data) / buckets)
        hi = max(lo + 1, int((i + 1) * len(data) / buckets))
        out.append(max(data[lo:hi]))
    return out


def normalise(values: List[float]) -> List[float]:
    top = max(values, default=0.0)
    if top <= 0:
        return [0.0 for _ in values]
    return [round(min(1.0, v / top), 3) for v in values]


def peaks_of(samples: np.ndarray, buckets: int = PEAKS) -> List[float]:
    flat = np.abs(np.asarray(samples, dtype=np.float32).reshape(-1))
    if flat.size == 0:
        return []
    count = min(buckets, flat.size)
    edges = np.linspace(0, flat.size, count + 1).astype(np.int64)
    found = [float(flat[edges[i]:max(edges[i] + 1, edges[i + 1])].max()) for i in range(count)]
    return normalise(pool(found, buckets))


def _window(duration: Optional[float], buckets: int) -> int:
    if not duration or duration <= 0:
        return DECODE_RATE // 100
    return max(1, int(math.ceil(duration * DECODE_RATE / max(1, buckets * 4))))


def _feed(proc: subprocess.Popen, data: bytes) -> None:
    try:
        proc.stdin.write(data)
    except (BrokenPipeError, OSError):
        pass
    finally:
        try:
            proc.stdin.close()
        except OSError:
            pass


def _ffmpeg_peaks(binary: str, src: Optional[str], data: Optional[bytes], duration: Optional[float], buckets: int) -> Optional[List[float]]:
    cmd = [binary, "-hide_banner", "-loglevel", "error", "-i", src if src else "pipe:0", "-vn", "-ac", "1",
           "-ar", str(DECODE_RATE), "-f", "s16le", "pipe:1"]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    writer = None
    if data is not None:
        writer = threading.Thread(target=_feed, args=(proc, data), daemon=True)
        writer.start()
    window = _window(duration, buckets)
    found: List[float] = []
    total = 0
    carry = np.zeros(0, dtype=np.int16)
    watchdog = threading.Timer(DECODE_TIMEOUT, proc.kill)
    watchdog.start()
    try:
        while True:
            block = proc.stdout.read(READ_CHUNK)
            if not block:
                break
            usable = len(block) - (len(block) % 2)
            total += usable // 2
            samples = np.concatenate([carry, np.frombuffer(block[:usable], dtype="<i2")])
            whole = (samples.size // window) * window
            if whole:
                found.extend(np.abs(samples[:whole].astype(np.int32)).reshape(-1, window).max(axis=1).tolist())
                if len(found) > MAX_FOUND:
                    found, window = [max(found[i:i + 2]) for i in range(0, len(found), 2)], window * 2
            carry = samples[whole:]
        if carry.size:
            found.append(float(np.abs(carry.astype(np.int32)).max()))
        proc.wait(timeout=DECODE_TIMEOUT)
    finally:
        watchdog.cancel()
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if writer is not None:
            writer.join(timeout=5)
    if proc.returncode != 0 or not found or (duration and total < duration * DECODE_RATE * MIN_DECODED):
        return None
    return normalise(pool(found, buckets))


def _wave_peaks(src: Union[str, BinaryIO], buckets: int) -> Optional[List[float]]:
    try:
        with wave.open(src, "rb") as handle:
            width, channels = handle.getsampwidth(), handle.getnchannels()
            raw = handle.readframes(handle.getnframes())
    except (wave.Error, EOFError, OSError):
        return None
    kinds = {1: np.uint8, 2: "<i2", 4: "<i4"}
    if width not in kinds or not raw:
        return None
    samples = np.frombuffer(raw[: len(raw) - len(raw) % (width * channels)], dtype=kinds[width]).astype(np.float32)
    if width == 1:
        samples = samples - 128.0
    return peaks_of(samples, buckets) or None


def decode(src: Optional[str] = None, data: Optional[bytes] = None, duration: Optional[float] = None,
           buckets: int = PEAKS) -> Optional[List[float]]:
    binary = ffmpeg_path()
    if binary:
        try:
            found = _ffmpeg_peaks(binary, src, data, duration, buckets)
        except (OSError, subprocess.SubprocessError, ValueError):
            found = None
        if found:
            return found
    if src and os.path.isfile(src):
        return _wave_peaks(src, buckets)
    if data is not None:
        return _wave_peaks(io.BytesIO(data), buckets)
    return None


def cached(media_id: int, src: str, duration: Optional[float]) -> Optional[List[float]]:
    path = cache_path(media_id)
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
            if isinstance(stored, list) and stored:
                return [float(v) for v in stored]
        except (OSError, ValueError, TypeError):
            pass
    found = decode(src=src, duration=duration)
    if not found:
        return None
    tmp = f"{path}.{secrets.token_hex(4)}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(found, handle)
        os.replace(tmp, path)
    except OSError:
        if os.path.isfile(tmp):
            os.unlink(tmp)
    keep_if_plain(media_id, path)
    return found


def keep_if_plain(media_id: int, path: str) -> bool:
    from .assetstore import keep_if_plain as keep

    return keep(media_id, path)


def image(peaks: List[float], width: int) -> Image.Image:
    height = max(2, int(width * 9 / 16))
    canvas = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    middle = height / 2
    draw.line([(0, middle), (width, middle)], fill=MIDLINE, width=1)
    stride = 3
    columns = pool(peaks, max(1, width // stride))
    reach = height * 0.42
    for i, value in enumerate(columns):
        span = max(1.0, value * reach)
        x = i * stride
        draw.rectangle([x, middle - span, x + stride - 2, middle + span], fill=BAR)
    return canvas
