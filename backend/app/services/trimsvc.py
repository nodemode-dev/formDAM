import os
import subprocess
from functools import lru_cache
from typing import List, Optional, Tuple

LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=11"
FALLBACK = (".flac", "flac")
ENCODERS = {
    ".mp3": "libmp3lame", ".m4a": "aac", ".aac": "aac", ".flac": "flac", ".ogg": "libvorbis", ".oga": "libvorbis",
    ".opus": "libopus", ".wma": "wmav2", ".caf": "alac", ".wav": "pcm_s16le", ".aiff": "pcm_s16be", ".aif": "pcm_s16be",
}
DEEP_PCM = {".wav": "pcm_s24le", ".aiff": "pcm_s24be", ".aif": "pcm_s24be"}


@lru_cache(maxsize=4)
def encoders(binary: str) -> frozenset:
    try:
        listing = subprocess.run([binary, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return frozenset()
    names = set()
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) >= 2 and len(parts[0]) == 6 and parts[0][0] == "A":
            names.add(parts[1])
    return frozenset(names)


def output_codec(ext: str, bit_depth: Optional[int], available: frozenset) -> Tuple[str, str]:
    ext = ext.lower()
    wanted = DEEP_PCM.get(ext) if (bit_depth or 0) > 16 else None
    wanted = wanted or ENCODERS.get(ext)
    if wanted and (wanted in available or wanted.startswith("pcm_")):
        return ext, wanted
    return FALLBACK


def command(binary: str, src: str, out: str, start: float, end: Optional[float], normalise: bool = False,
            codec: Optional[str] = None, sample_rate: Optional[int] = None) -> List[str]:
    cmd = [binary, "-hide_banner", "-loglevel", "error", "-y"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", src]
    if end:
        cmd += ["-t", f"{float(end) - start:.3f}"]
    if not normalise:
        return cmd + ["-map", "0", "-map_metadata", "0", "-c", "copy", out]
    cmd += ["-map", "0:a:0", "-map_metadata", "0", "-vn", "-af", LOUDNORM, "-c:a", codec or "flac"]
    if sample_rate:
        cmd += ["-ar", str(int(sample_rate))]
    return cmd + [out]


def target_name(stem: str, ext: str, normalise: bool) -> str:
    suffix = "_trim_loud" if normalise else "_trim"
    return f"{stem}{suffix}{ext}"


def ext_of(name: str, fallback: str) -> str:
    return os.path.splitext(name)[1] or fallback
