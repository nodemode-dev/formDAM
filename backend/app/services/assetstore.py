import json
import os
import secrets
from typing import Any, Optional

from PIL import Image

PREVIEW_VER = 1
PREVIEW_LONG = 1024
MAX_READ = 512 * 1024 * 1024


def preview_path(media_id: int) -> str:
    from .thumbs import thumb_folder

    return os.path.join(thumb_folder(), f"{media_id}_preview_v{PREVIEW_VER}.webp")


def extra_path(media_id: int, tag: str, ext: str) -> str:
    from .thumbs import thumb_folder

    return os.path.join(thumb_folder(), f"{media_id}_{tag}_v{PREVIEW_VER}.{ext}")


def keep_if_plain(media_id: int, path: str) -> bool:
    from .. import vaultcrypt
    from ..db import q1

    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    if row is not None and not vaultcrypt.protected(row) and not vaultcrypt.is_vaulted(media_id):
        return True
    discard(path)
    return False


def discard(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _atomic(path: str, write) -> bool:
    tmp = f"{path}.{secrets.token_hex(4)}.tmp"
    try:
        write(tmp)
        os.replace(tmp, path)
        return True
    except (OSError, ValueError):
        return False
    finally:
        discard(tmp)


def save_image(media_id: int, img: Image.Image, path: Optional[str] = None, long_side: int = PREVIEW_LONG) -> Optional[str]:
    target = path or preview_path(media_id)
    frame = img.convert("RGBA" if "A" in img.getbands() else "RGB")
    frame.thumbnail((long_side, long_side), Image.Resampling.LANCZOS)
    if not _atomic(target, lambda tmp: frame.save(tmp, "WEBP", quality=82, method=4)):
        return None
    return target if keep_if_plain(media_id, target) else None


def save_json(media_id: int, tag: str, value: Any) -> Optional[str]:
    target = extra_path(media_id, tag, "json")

    def write(tmp: str) -> None:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(value, handle, separators=(",", ":"))

    if not _atomic(target, write):
        return None
    return target if keep_if_plain(media_id, target) else None


def load_json(media_id: int, tag: str) -> Optional[Any]:
    try:
        with open(extra_path(media_id, tag, "json"), "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def read_capped(path: str) -> Optional[bytes]:
    try:
        if os.path.getsize(path) > MAX_READ:
            return None
        with open(path, "rb") as handle:
            return handle.read()
    except OSError:
        return None
