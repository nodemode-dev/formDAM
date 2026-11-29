import json
import logging
import os
import threading
from typing import Any, Dict, List, Optional

from ..config import library_root
from ..db import ex, q, q1, reset_thread_conn
from . import assetkinds, assetstore, classify, libraryfs

INT_LIMIT = 2 ** 31 - 1
logger = logging.getLogger(__name__)

PENDING, DONE, NONE = 0, 1, 2
MAX_TEXT = 200_000
BATCH = 50
_wake = threading.Event()
_halt = threading.Event()
_state: Dict[str, Optional[threading.Thread]] = {"worker": None}
_lock = threading.Lock()


def _kinds_sql() -> str:
    return ",".join(f"'{k}'" for k in classify.FILE_KINDS)


def pending_ids(limit: int = BATCH) -> List[int]:
    rows = q(f"""SELECT id FROM media WHERE kind IN ({_kinds_sql()}) AND preview_state=0 AND trashed_ts IS NULL
                 AND hidden=0 AND private=0 AND id NOT IN (SELECT media_id FROM vault_items) ORDER BY id LIMIT ?""", (limit,))
    return [row["id"] for row in rows]


def _clean_text(text: Optional[str]) -> Optional[str]:
    if text is None:
        return None
    flat = " ".join(text.split())
    return _text(flat[:MAX_TEXT])


def _store(row, found: assetkinds.Extract) -> None:
    media_id = row["id"]
    sets = ["asset_json=?", "pages=?", "preview_state=?"]
    vals: List[Any] = [json.dumps(found.meta, separators=(",", ":"), default=str), _bounded(found.pages),
                       DONE if found.preview is not None else NONE]
    for column, value in (("width", found.width), ("height", found.height), ("duration", found.duration)):
        if value is not None:
            sets.append(f"{column}=?")
            vals.append(_bounded(value))
    if found.title and not row["title"]:
        sets.append("title=?")
        vals.append(_text(found.title[:300]))
    if found.text is not None:
        sets.append("ocr_text=?")
        vals.append(_clean_text(found.text))
    if found.created_ts and row["created_src"] not in ("exif", "adjusted"):
        sets += ["created_ts=?", "created_src=?"]
        vals += [found.created_ts, "file"]
    ex(f"UPDATE media SET {', '.join(sets)} WHERE id=?", (*vals, media_id))


def _bounded(value: Any) -> Any:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if number != number or not -INT_LIMIT <= number <= INT_LIMIT:
        return None
    return int(value) if isinstance(value, int) else number


def _text(value: str) -> str:
    return value.encode("utf-8", "replace").decode("utf-8")


def process(media_id: int) -> bool:
    from .. import vaultcrypt

    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    if row is None or not classify.is_file_kind(row["kind"]) or vaultcrypt.protected(row) or vaultcrypt.is_vaulted(media_id):
        return False
    path = libraryfs.abs_path(row["rel_path"])
    handler = assetkinds.handler_for(row["kind"], row["subkind"])
    found = assetkinds.Extract()
    if handler is not None and os.path.isfile(path):
        try:
            found = handler(path, dict(row))
        except Exception as exc:
            logger.warning("preview for item %s failed: %s", media_id, exc)
            found = assetkinds.Extract(meta={"error": "This file could not be read"})
    if found.preview is not None and assetstore.save_image(media_id, found.preview) is None:
        found = assetkinds.Extract(**{**found.__dict__, "preview": None})
    try:
        for tag, value in found.extras.items():
            assetstore.save_json(media_id, tag, value)
        _store(row, found)
    except Exception as exc:
        logger.warning("preview for item %s could not be stored: %s", media_id, exc)
        ex("UPDATE media SET asset_json=?, preview_state=? WHERE id=?",
           (json.dumps({"error": "This file could not be read"}), NONE, media_id))
    return True


def drain(limit: Optional[int] = None) -> int:
    root = library_root()
    done = 0
    seen: set = set()
    with _lock:
        while not _halt.is_set() and library_root() == root:
            ids = [media_id for media_id in pending_ids() if media_id not in seen]
            if not ids:
                break
            for media_id in ids:
                if _halt.is_set() or library_root() != root:
                    return done
                seen.add(media_id)
                process(media_id)
                done += 1
                if limit is not None and done >= limit:
                    return done
    return done


def _loop() -> None:
    while not _halt.is_set():
        _wake.wait(60)
        _wake.clear()
        if _halt.is_set():
            break
        try:
            drain()
        except Exception as exc:
            logger.warning("asset previews stopped: %s", exc)
        finally:
            reset_thread_conn()


def requeue(media_id: int) -> None:
    ex("UPDATE media SET preview_state=0 WHERE id=? AND preview_state<>0", (media_id,))
    kick()


def kick() -> None:
    _wake.set()


def startup() -> None:
    if _state["worker"] is None:
        _halt.clear()
        _state["worker"] = threading.Thread(target=_loop, name="asset-previews", daemon=True)
        _state["worker"].start()
    _wake.set()


def stop() -> None:
    thread = _state["worker"]
    if thread is None:
        return
    _halt.set()
    _wake.set()
    thread.join()
    _state["worker"] = None
    _wake.clear()
