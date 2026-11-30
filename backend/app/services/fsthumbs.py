import glob
import hashlib
import os
from typing import Any, List, Optional

from ..config import cache_dir, originals_dir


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


def _rows(full: str, name: Optional[str], size: Optional[int]) -> List[Any]:
    from ..db import q

    paths = [full]
    library = originals_dir()
    if _inside(full, library):
        paths.append(os.path.relpath(full, library))
    rows = [row for path in paths for row in q("SELECT * FROM media WHERE rel_path=?", (path,))]
    if name is not None and size is not None:
        rows += q("SELECT * FROM media WHERE name=? AND size=?", (name, size))
    return rows


class ProtectedIndex:
    def __init__(self) -> None:
        from .. import vaultcrypt
        from ..db import q

        library = originals_dir()
        self.paths, self.named = set(), set()
        for row in q("SELECT * FROM media WHERE hidden=1 OR trashed_ts IS NOT NULL OR private=1 OR live_of IS NOT NULL"):
            if not vaultcrypt.protected(row):
                continue
            rel = row["rel_path"]
            self.paths.add(rel if os.path.isabs(rel) else os.path.join(library, rel))
            self.named.add((row["name"], row["size"]))

    def covers(self, full: str, name: str, size: int) -> bool:
        return full in self.paths or (name, size) in self.named


def is_protected(full: str, name: Optional[str] = None, size: Optional[int] = None) -> bool:
    from .. import vaultcrypt

    return any(vaultcrypt.protected(row) for row in _rows(full, name, size))
