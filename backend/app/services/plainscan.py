import hashlib
import logging
import os
import time
from typing import Any, Dict, Iterator, List, Optional, Set

from ..config import library_root
from ..db import connect, ex, exn, q, q1, setting_get, setting_set

logger = logging.getLogger(__name__)

TABLES = """
CREATE TABLE IF NOT EXISTS known_folders(
  path TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  seen_ts REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS plain_copies(
  id INTEGER PRIMARY KEY,
  media_id INTEGER NOT NULL,
  path TEXT NOT NULL UNIQUE,
  size INTEGER NOT NULL,
  mtime REAL NOT NULL,
  found_ts REAL NOT NULL,
  state TEXT NOT NULL DEFAULT 'found'
);
"""
DONE_KEY = "plain_scan_v1"
MAX_DEPTH = 3
MAX_FILES = 50_000
MAX_FOLDERS = 2_000
CHUNK = 1 << 20


def ensure() -> None:
    connect().executescript(TABLES)


def remember_folder(path: str, source: str) -> None:
    folder = os.path.abspath(path if os.path.isdir(path) else os.path.dirname(path))
    if _inside_library(folder):
        return
    ensure()
    ex("INSERT INTO known_folders(path, source, seen_ts) VALUES(?,?,?) ON CONFLICT(path) DO UPDATE SET seen_ts=excluded.seen_ts",
       (folder, source, time.time()))


def _inside_library(path: str) -> bool:
    root = os.path.abspath(library_root())
    try:
        return os.path.commonpath([root, os.path.abspath(path)]) == root
    except ValueError:
        return False


def roots() -> List[str]:
    ensure()
    found = [row["path"] for row in q("SELECT path FROM known_folders ORDER BY seen_ts DESC LIMIT ?", (MAX_FOLDERS,))]
    for row in q("SELECT rel_path FROM media WHERE referenced=1"):
        if os.path.isabs(row["rel_path"]):
            found.append(os.path.dirname(row["rel_path"]))
    unique, seen = [], set()
    for path in found:
        if path not in seen and os.path.isdir(path) and not _inside_library(path):
            seen.add(path)
            unique.append(path)
    return unique[:MAX_FOLDERS]


def _walk(root: str, seen: Set[str]) -> Iterator[os.DirEntry]:
    stack = [(root, 0)]
    while stack:
        folder, depth = stack.pop()
        real = os.path.realpath(folder)
        if real in seen:
            continue
        seen.add(real)
        try:
            entries = list(os.scandir(folder))
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith("."):
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    if depth < MAX_DEPTH and not _inside_library(entry.path):
                        stack.append((entry.path, depth + 1))
                elif entry.is_file(follow_symlinks=False):
                    yield entry
            except OSError:
                continue


def _digest(path: str) -> Optional[str]:
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(CHUNK), b""):
                digest.update(block)
    except OSError:
        return None
    return digest.hexdigest()


def _protected_by_size() -> Dict[int, List[Any]]:
    by_size: Dict[int, List[Any]] = {}
    for row in q("SELECT m.id, m.sha256, m.size FROM media m JOIN vault_items v ON v.media_id=m.id"):
        by_size.setdefault(row["size"], []).append(row)
    return by_size


def scan(state: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
    ensure()
    counts = {"folders": 0, "files": 0, "hashed": 0, "found": 0}
    if state is not None:
        state["counts"] = counts
    by_size = _protected_by_size()
    if not by_size:
        return counts
    seen: Set[str] = set()
    for root in roots():
        counts["folders"] += 1
        for entry in _walk(root, seen):
            counts["files"] += 1
            if counts["files"] > MAX_FILES:
                return counts
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            matches = by_size.get(st.st_size)
            if not matches:
                continue
            digest = _digest(entry.path)
            counts["hashed"] += 1
            hit = next((row for row in matches if row["sha256"] == digest), None)
            if hit is not None and _record(hit["id"], entry.path, st):
                counts["found"] += 1
    return counts


def _record(media_id: int, path: str, st: os.stat_result) -> bool:
    known = q1("SELECT state FROM plain_copies WHERE path=?", (path,))
    if known is not None and known["state"] in ("ignored", "found"):
        return known["state"] == "found"
    ex("""INSERT INTO plain_copies(media_id, path, size, mtime, found_ts, state) VALUES(?,?,?,?,?, 'found')
          ON CONFLICT(path) DO UPDATE SET media_id=excluded.media_id, size=excluded.size, mtime=excluded.mtime,
          found_ts=excluded.found_ts, state='found'""", (media_id, path, st.st_size, st.st_mtime, time.time()))
    return True


def listing() -> List[Dict[str, Any]]:
    ensure()
    out = []
    for row in q("""SELECT p.id, p.media_id, p.path, p.size, p.found_ts, m.name FROM plain_copies p
                    JOIN media m ON m.id=p.media_id WHERE p.state='found' ORDER BY p.found_ts DESC, p.id"""):
        if os.path.isfile(row["path"]):
            out.append(dict(row))
        else:
            ex("DELETE FROM plain_copies WHERE id=?", (row["id"],))
    return out


def ignore(copy_id: int) -> bool:
    ensure()
    return exn("UPDATE plain_copies SET state='ignored' WHERE id=? AND state='found'", (copy_id,)) > 0


class NotMovable(ValueError):
    pass


def move(copy_id: int) -> Dict[str, Any]:
    from .. import vaultcrypt
    from . import fsthumbs, vaultrefs

    ensure()
    copy = q1("SELECT * FROM plain_copies WHERE id=? AND state='found'", (copy_id,))
    if copy is None or not os.path.isfile(copy["path"]):
        raise NotMovable("That file is no longer there")
    row = q1("SELECT * FROM media WHERE id=?", (copy["media_id"],))
    sealed = vaultcrypt.sealed_for(copy["media_id"]) if row is not None and vaultcrypt.protected(row) else None
    if sealed is None:
        raise NotMovable("That item is no longer in the vault")
    if not vaultrefs.sealed_matches(sealed, copy["path"]):
        ex("UPDATE plain_copies SET state='changed' WHERE id=?", (copy_id,))
        raise NotMovable("The file changed since the scan and no longer matches the vault copy, so it was left alone")
    vaultrefs.remove_original(copy["path"])
    fsthumbs.forget(copy["path"])
    item = q1("SELECT home_rel FROM vault_items WHERE media_id=?", (copy["media_id"],))
    if item is not None and not row["referenced"] and not os.path.isabs(item["home_rel"]):
        _adopt_home(copy["media_id"], copy["path"])
    ex("UPDATE plain_copies SET state='moved' WHERE id=?", (copy_id,))
    return {"id": copy_id, "media_id": copy["media_id"], "path": copy["path"]}


def _adopt_home(media_id: int, path: str) -> None:
    ex("UPDATE vault_items SET home_rel=? WHERE media_id=?", (path, media_id))
    ex("UPDATE media SET referenced=1, rel_path=? WHERE id=? AND EXISTS(SELECT 1 FROM vault_items WHERE media_id=?)",
       (path, media_id, media_id))


def start_once() -> None:
    import threading

    ensure()
    if setting_get(DONE_KEY):
        return
    if q1("SELECT 1 FROM vault_items LIMIT 1") is None:
        setting_set(DONE_KEY, str(time.time()))
        return
    threading.Thread(target=_background_once, name="plain-scan", daemon=True).start()


def _background_once() -> None:
    from ..db import reset_thread_conn

    try:
        run_once()
    finally:
        reset_thread_conn()


def run_once() -> None:
    if setting_get(DONE_KEY):
        return
    try:
        counts = scan()
        logger.info("plain copy scan: %s", counts)
    except Exception as exc:
        logger.warning("plain copy scan stopped: %s", exc)
        return
    setting_set(DONE_KEY, str(time.time()))
