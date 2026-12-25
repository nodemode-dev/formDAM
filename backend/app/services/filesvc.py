import glob
import os
import shutil
import subprocess
import sys
import uuid
from typing import Any, Dict, List, Optional

from ..db import ex, q1
from . import libraryfs, renamesvc


def _unique(path: str, taken: Optional[set] = None, freed: Optional[set] = None) -> str:
    base, ext = os.path.splitext(path)
    cand, i = path, 1
    while (os.path.exists(cand) and os.path.normcase(cand) not in (freed or ())) or (taken is not None and cand in taken):
        cand = f"{base}-{i}{ext}"
        i += 1
    return cand


def rename_plan(ids: List[int], template: str, start: int = 1, custom: str = "") -> List[Dict[str, Any]]:
    from .. import vaultcrypt

    plan, taken, items, freed = [], set(), [], set()
    for n, media_id in enumerate(ids):
        row = q1("SELECT * FROM media WHERE id=?", (media_id,))
        if row is None:
            continue
        _, ext = os.path.splitext(row["name"])
        new_name = renamesvc.expand(template, dict(row), start + n, custom) + ext
        entry = {"id": media_id, "old": row["name"], "new": new_name, "ok": True, "reason": ""}
        src = None
        if vaultcrypt.is_vaulted(media_id) or vaultcrypt.protected(row):
            entry.update(ok=False, reason="Hidden, deleted or private items keep their names")
        else:
            src = libraryfs.abs_path(row["rel_path"])
            if os.path.normcase(os.path.join(os.path.dirname(src), new_name)) == os.path.normcase(src):
                entry.update(new=row["name"], ok=False, reason="Unchanged")
                taken.add(src)
                src = None
            else:
                freed.add(os.path.normcase(src))
        items.append((entry, src))
    for entry, src in items:
        if src is not None:
            dest = _unique(os.path.join(os.path.dirname(src), entry["new"]), taken, freed)
            if os.path.normcase(dest) == os.path.normcase(src):
                entry.update(ok=False, reason="Unchanged")
            entry["new"] = os.path.basename(dest)
            taken.add(dest)
        plan.append(entry)
    return plan


def rename(ids: List[int], template: str, start: int = 1, custom: str = "") -> List[Dict[str, Any]]:
    plan = rename_plan(ids, template, start, custom)
    moves, holders = [], {}
    for entry in plan:
        if not entry["ok"]:
            continue
        row = q1("SELECT * FROM media WHERE id=?", (entry["id"],))
        src = libraryfs.abs_path(row["rel_path"])
        move = {"entry": entry, "row": row, "src": src, "at": src, "side": None, "done": False,
                "dest": os.path.join(os.path.dirname(src), entry["new"])}
        moves.append(move)
        holders[os.path.normcase(src)] = move
    for first in moves:
        chain, seen, move = [], set(), first
        while move is not None and not move["done"] and id(move) not in seen:
            seen.add(id(move))
            chain.append(move)
            move = holders.get(os.path.normcase(move["dest"]))
        try:
            if move is not None and id(move) in seen:
                _park(move)
            for step in reversed(chain):
                _apply(step, _still_held(holders.get(os.path.normcase(step["dest"]))))
        finally:
            for step in chain:
                if not step["done"] and step["at"] != step["src"]:
                    _restore(step)
    return plan


def _sidecar(src: str) -> Optional[str]:
    stem = os.path.splitext(src)[0]
    paired = [p for p in glob.glob(glob.escape(stem) + ".*") if not p.lower().endswith(".xmp")]
    for side in (src + ".xmp", stem + ".xmp"):
        if os.path.isfile(side):
            return side if side == src + ".xmp" or not paired else None
    return None


def _move_sidecar(side: Optional[str], path: str) -> None:
    target = os.path.splitext(path)[0] + ".xmp"
    if side and not os.path.exists(target):
        try:
            os.rename(side, target)
        except OSError:
            pass


def _record(move: Dict[str, Any], path: str) -> None:
    rel = path if move["row"]["referenced"] else os.path.relpath(path, libraryfs.originals_dir())
    ex("UPDATE media SET rel_path=?, name=? WHERE id=?", (rel, os.path.basename(path), move["entry"]["id"]))


def _park(move: Dict[str, Any]) -> None:
    # names that swap: one file steps aside under a hidden name until its target is free
    temp = os.path.join(os.path.dirname(move["src"]), f".dam-rename-{uuid.uuid4().hex}{os.path.splitext(move['src'])[1]}")
    try:
        os.rename(move["src"], temp)
    except OSError:
        return
    move["at"] = temp
    _record(move, temp)
    side = _sidecar(move["src"])
    if side:
        try:
            os.rename(side, temp + ".xmp")
            move["side"] = temp + ".xmp"
        except OSError:
            pass


def _restore(move: Dict[str, Any]) -> None:
    back = _unique(move["src"])
    try:
        os.rename(move["at"], back)
    except OSError:
        return
    move["at"] = move["src"]
    _move_sidecar(move["side"], back)
    _record(move, back)
    if back != move["src"]:
        move["entry"]["new"] = os.path.basename(back)


def _still_held(holder: Optional[Dict[str, Any]]) -> bool:
    # an item whose file is missing keeps its name in the catalog, or two items would point at one file
    return holder is not None and holder["at"] == holder["src"] and not (holder["done"] and holder["entry"]["ok"])


def _apply(move: Dict[str, Any], held: bool) -> None:
    move["done"] = True
    entry, src, dest, parked = move["entry"], move["src"], move["dest"], move["at"] != move["src"]
    reason = "Name taken" if held or os.path.exists(dest) else ""
    if not reason:
        try:
            os.rename(move["at"], dest)
        except OSError:
            reason = "The file could not be renamed"
    if reason:
        entry.update(ok=False, reason=reason)
        if parked:
            _restore(move)
        return
    move["at"] = src
    _move_sidecar(move["side"] if parked else _sidecar(src), dest)
    _record(move, dest)


def copy_originals(ids: List[int], dest: str, state: Dict[str, Any]) -> None:
    from .. import vaultcrypt

    os.makedirs(dest, exist_ok=True)
    counts = {"copied": 0, "skipped": 0}
    state["counts"] = counts
    for media_id in ids:
        row = q1("SELECT * FROM media WHERE id=?", (media_id,))
        if row is None or vaultcrypt.protected(row) or vaultcrypt.is_vaulted(media_id):
            counts["skipped"] += 1
            continue
        src = libraryfs.abs_path(row["rel_path"])
        if not os.path.isfile(src):
            counts["skipped"] += 1
            continue
        target = _unique(os.path.join(dest, row["name"]))
        shutil.copy2(src, target)
        counts["copied"] += 1


def _run(args: List[str]) -> bool:
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def reveal(path: str) -> bool:
    if sys.platform == "darwin":
        return _run(["open", "-R", path])
    if os.name == "nt":
        return _run(["explorer", "/select,", path])
    return _run(["xdg-open", os.path.dirname(path)])


def open_with(path: str, app: Optional[str] = None) -> bool:
    if app and app not in editor_apps():
        return False
    if sys.platform == "darwin":
        return _run(["open", "-a", app, path] if app else ["open", path])
    if os.name == "nt":
        if app:
            return _run([app, path])
        os.startfile(path)  # type: ignore[attr-defined]
        return True
    return _run([app, path] if app else ["xdg-open", path])


def open_url(url: str) -> bool:
    if sys.platform == "darwin":
        return _run(["open", url])
    if os.name == "nt":
        os.startfile(url)  # type: ignore[attr-defined]
        return True
    return _run(["xdg-open", url])


def editor_apps() -> List[str]:
    if sys.platform != "darwin":
        return []
    names = []
    for folder in ("/Applications", os.path.expanduser("~/Applications")):
        if not os.path.isdir(folder):
            continue
        for entry in sorted(os.listdir(folder)):
            if entry.endswith(".app"):
                names.append(entry[:-4])
    return names
