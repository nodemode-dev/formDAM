import hashlib
import os

CHUNK = 1 << 20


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


def remove_original(src: str) -> None:
    try:
        os.remove(src)
    except OSError as exc:
        raise OriginalKept(f"the original at {src} could not be removed: {exc}") from exc
    if os.path.exists(src):
        raise OriginalKept(f"the original at {src} is still there")


def restore_path(original: str, taken) -> str:
    if not os.path.exists(original) and not taken(original):
        return original
    stem, ext = os.path.splitext(original)
    for n in range(1, 10000):
        label = " (restored)" if n == 1 else f" (restored {n})"
        candidate = f"{stem}{label}{ext}"
        if not os.path.exists(candidate) and not taken(candidate):
            return candidate
    raise OriginalKept(f"no free name beside {original}")
