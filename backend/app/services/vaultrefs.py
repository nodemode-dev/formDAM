import hashlib
import os
from typing import Callable, Dict, Optional, Tuple

CHUNK = 1 << 20
OWN_SIDECAR = b'x:xmptk="FormDAM"'
Stamp = Tuple[float, int]
_failed: Dict[int, Stamp] = {}


class OriginalKept(RuntimeError):
    pass


def _file_digest(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def sealed_matches(sealed, src: str) -> bool:
    digest = hashlib.sha256()
    if sealed.size:
        for block in sealed.iter_range(0, sealed.size - 1):
            digest.update(block)
    return sealed.size == os.path.getsize(src) and digest.hexdigest() == _file_digest(src)


def stamp(path: str) -> Optional[Stamp]:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime, st.st_size


def recently_failed(media_id: int, current: Optional[Stamp]) -> bool:
    return current is not None and _failed.get(media_id) == current


def mark_failed(media_id: int, current: Optional[Stamp]) -> None:
    if current is not None:
        _failed[media_id] = current


def clear_failed(media_id: int) -> None:
    _failed.pop(media_id, None)


def own_sidecar(src: str) -> Optional[str]:
    from . import xmpsvc

    side = xmpsvc.find_sidecar(src)
    if side is None:
        return None
    try:
        with open(side, "rb") as handle:
            head = handle.read(4096)
    except OSError:
        return None
    return side if OWN_SIDECAR in head else None


def fsync_dir(folder: str) -> None:
    try:
        handle = os.open(folder, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(handle)
    except OSError:
        pass
    finally:
        os.close(handle)


def remove_original(src: str) -> None:
    try:
        os.remove(src)
    except OSError as exc:
        raise OriginalKept(f"the original at {src} could not be removed: {exc}") from exc
    if os.path.exists(src):
        raise OriginalKept(f"the original at {src} is still there")


def _claim(path: str) -> bool:
    try:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
    except FileExistsError:
        return False
    return True


def restore_path(original: str, taken: Callable[[str], bool]) -> str:
    os.makedirs(os.path.dirname(original), exist_ok=True)
    stem, ext = os.path.splitext(original)
    for n in range(10000):
        candidate = original if n == 0 else f"{stem}{' (restored)' if n == 1 else f' (restored {n})'}{ext}"
        if not taken(candidate) and _claim(candidate):
            return candidate
    raise OriginalKept(f"no free name beside {original}")
