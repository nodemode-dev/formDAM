import io
import os
import secrets
import subprocess
from typing import Optional

from PIL import Image

from ..config import cache_dir
from ..dedup.visual import ffmpeg_path
from . import libraryfs

SIZES = (192, 384, 768)


def _bucket(requested: int) -> int:
    for size in SIZES:
        if requested <= size:
            return size
    return SIZES[-1]


THUMB_VER = 4


def thumb_folder() -> str:
    folder = os.path.join(cache_dir(), "thumbs")
    os.makedirs(folder, exist_ok=True)
    return folder


def thumb_path(media_id: int, size: int) -> str:
    return os.path.join(thumb_folder(), f"{media_id}_{size}_v{THUMB_VER}.webp")


def legacy_thumb_path(media_id: int, size: int) -> str:
    return os.path.join(thumb_folder(), f"{media_id}_{size}_v3.jpg")


def convert_legacy(src: str, dst: str) -> bool:
    """Re-encode one legacy JPEG thumb to WebP; atomic, best-effort."""
    tmp = dst + ".tmp"
    try:
        with Image.open(src) as img:
            img.convert("RGB").save(tmp, "WEBP", quality=80, method=4)
        os.replace(tmp, dst)
        try:
            os.unlink(src)
        except OSError:
            pass
        return True
    except Exception:
        if os.path.isfile(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
        return False


def ensure_thumb(media_id: int, rel_path: str, kind: str, requested: int, sealing: bool = False) -> Optional[str]:
    size = _bucket(requested)
    out = thumb_path(media_id, size)
    if os.path.isfile(out):
        return out
    legacy = legacy_thumb_path(media_id, size)
    if os.path.isfile(legacy) and convert_legacy(legacy, out):
        return out
    src = libraryfs.abs_path(rel_path)
    if not os.path.isfile(src):
        return None
    from . import classify

    if classify.is_file_kind(kind):
        return file_thumb(media_id, kind, size, out, sealing)
    if kind == "image":
        try:
            from . import decode, editsvc

            frame = editsvc.render_still(media_id, src, size)
            if frame is None:
                frame = decode.open_image(src, rel_path, max_long=size)
            if frame is None:
                return None
            tmp = f"{out}.{secrets.token_hex(4)}.tmp"
            try:
                frame.convert("RGB").save(tmp, "WEBP", quality=80, method=4)
                os.replace(tmp, out)
            finally:
                _discard(tmp)
            return out
        except Exception:
            return None
    if kind == "audio":
        frame = audio_still(src, size, media_id)
        if frame is not None:
            from .waveform import keep_if_plain

            saved = _save_webp(frame, out)
            return saved if saved and (sealing or keep_if_plain(media_id, saved)) else None
    ffmpeg = ffmpeg_path()
    if ffmpeg and kind != "audio":
        token = secrets.token_hex(4)
        grab, tmp = f"{out}.{token}.frame.jpg", f"{out}.{token}.tmp"
        for seek in ("0", "0.5"):
            try:
                subprocess.run(
                    [ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", seek, "-i", src,
                     "-frames:v", "1", "-vf", f"scale={size}:-2", "-y", grab],
                    capture_output=True, timeout=30, check=True,
                )
                if os.path.isfile(grab) and os.path.getsize(grab) > 0:
                    with Image.open(grab) as img:
                        img.convert("RGB").save(tmp, "WEBP", quality=80, method=4)
                    os.replace(tmp, out)
                    os.unlink(grab)
                    for stale in (f"{media_id}_{size}_ph.webp", f"{media_id}_{size}_ph.jpg"):
                        stale_path = os.path.join(os.path.dirname(out), stale)
                        if os.path.isfile(stale_path):
                            os.unlink(stale_path)
                    return out
            except Exception:
                pass
            for leftover in (grab, tmp):
                _discard(leftover)
    ph = os.path.join(os.path.dirname(out), f"{media_id}_{size}_ph.webp")
    if not os.path.isfile(ph):
        _placeholder_poster(ph, size)
    return ph if os.path.isfile(ph) else None


def card_path(media_id: int, size: int) -> str:
    return os.path.join(thumb_folder(), f"{media_id}_card_{size}_v{THUMB_VER}.webp")


def file_thumb(media_id: int, kind: str, size: int, out: str, sealing: bool = False) -> Optional[str]:
    from . import assetstore, assetwork, cards
    from ..db import q1

    preview = assetstore.preview_path(media_id)
    if os.path.isfile(preview):
        try:
            with Image.open(preview) as img:
                frame = img.convert("RGB")
            frame.thumbnail((size, size), Image.Resampling.LANCZOS)
            saved = _save_webp(frame, out)
            return saved if saved and (sealing or assetstore.keep_if_plain(media_id, saved)) else None
        except Exception:
            return None
    row = q1("SELECT name, subkind, preview_state FROM media WHERE id=?", (media_id,))
    if row is None:
        return None
    if row["preview_state"] == assetwork.DONE and not sealing:
        assetwork.requeue(media_id)
    target = card_path(media_id, size)
    if not os.path.isfile(target):
        ext = os.path.splitext(row["name"])[1].lstrip(".") or kind
        card = cards.kind_card(ext, [row["name"]], row["subkind"] or kind, size)
        saved = _save_webp(card, target)
        if not saved or not (sealing or assetstore.keep_if_plain(media_id, saved)):
            return None
    return target


def cover_art(src: str, size: int) -> Optional[Image.Image]:
    ffmpeg = ffmpeg_path()
    if not ffmpeg:
        return None
    try:
        done = subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", src, "-an", "-map", "0:v:0", "-frames:v", "1",
             "-vf", f"scale={size}:-2", "-f", "image2pipe", "-c:v", "png", "pipe:1"],
            capture_output=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0 or not done.stdout:
        return None
    try:
        with Image.open(io.BytesIO(done.stdout)) as img:
            return img.convert("RGB")
    except Exception:
        return None


def audio_still(src: str, size: int, media_id: Optional[int] = None) -> Optional[Image.Image]:
    from . import waveform

    art = cover_art(src, size)
    if art is not None:
        return art
    if media_id is None:
        peaks = waveform.decode(src=src)
    else:
        from ..db import q1

        row = q1("SELECT duration FROM media WHERE id=?", (media_id,))
        peaks = waveform.cached(media_id, src, row["duration"] if row else None)
    return waveform.image(peaks, size) if peaks else None


def _save_webp(frame: Image.Image, out: str) -> Optional[str]:
    tmp = f"{out}.{secrets.token_hex(4)}.tmp"
    try:
        frame.convert("RGB").save(tmp, "WEBP", quality=80, method=4)
        os.replace(tmp, out)
        return out
    except Exception:
        return None
    finally:
        _discard(tmp)


def _placeholder_poster(target: str, size: int) -> None:
    height = max(2, int(size * 9 / 16))
    img = Image.new("RGB", (size, height), (24, 22, 18))
    tmp = f"{target}.{secrets.token_hex(4)}.tmp"
    try:
        img.save(tmp, "WEBP", quality=80, method=4)
        os.replace(tmp, target)
    finally:
        _discard(tmp)


def _discard(path: str) -> None:
    if os.path.isfile(path):
        try:
            os.unlink(path)
        except OSError:
            pass
