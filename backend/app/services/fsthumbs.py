import glob
import hashlib
import os
from typing import Optional

from ..config import cache_dir, originals_dir
from ..db import q1


def folder() -> str:
    return os.path.join(cache_dir(), "fsthumbs")


def _prefix(full: str) -> str:
    return hashlib.sha1(full.encode("utf-8", "surrogateescape")).hexdigest()[:16]


def thumb_file(full: str, st: os.stat_result, size: int) -> str:
    key = hashlib.sha1(f"{full}|{st.st_mtime}|{st.st_size}|{size}".encode("utf-8", "surrogateescape")).hexdigest()
    return os.path.join(folder(), f"{_prefix(full)}_{key}.webp")


def forget(full: str) -> None:
    base = folder()
    stale = glob.glob(os.path.join(glob.escape(base), f"{_prefix(full)}_*"))
    stale += [path for path in glob.glob(os.path.join(glob.escape(base), "*")) if "_" not in os.path.basename(path)]
    for path in stale:
        try:
            os.unlink(path)
        except OSError:
            pass


def _inside(full: str, library: str) -> bool:
    try:
        return os.path.isabs(full) and os.path.commonpath([library, full]) == library
    except ValueError:
        return False


def owner(full: str, name: Optional[str] = None, size: Optional[int] = None):
    paths = [full]
    library = originals_dir()
    if _inside(full, library):
        paths.append(os.path.relpath(full, library))
    for path in paths:
        row = q1("SELECT * FROM media WHERE rel_path=? LIMIT 1", (path,))
        if row is not None:
            return row
    if name is not None and size is not None:
        return q1("SELECT * FROM media WHERE name=? AND size=? LIMIT 1", (name, size))
    return None


def is_protected(full: str, name: Optional[str] = None, size: Optional[int] = None) -> bool:
    from .. import vaultcrypt

    row = owner(full, name, size)
    return row is not None and vaultcrypt.protected(row)
