import hashlib
import os
import shutil
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..config import originals_dir
from ..db import ex, q1
from . import classify, mediainfo

HASH_CHUNK = 1 << 20


def sha256_of(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            block = handle.read(HASH_CHUNK)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def gather_items(root: str) -> List[Any]:
    from . import sequences

    found: List[Any] = []
    if os.path.isfile(root):
        kind, _ = classify.media_kind(os.path.basename(root))
        return [root] if kind or _lottie_json(root) else []
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        visible = sorted(name for name in names if not name.startswith("."))
        groups, singles = sequences.group(base, visible)
        found.extend(groups)
        for name in singles:
            kind, _ = classify.media_kind(name)
            if kind or _lottie_json(os.path.join(base, name)):
                found.append(os.path.join(base, name))
    return found


def _lottie_json(path: str) -> bool:
    if not path.lower().endswith(".json"):
        return False
    from . import lottieres

    return lottieres.sniff(path)


def gather_media(root: str) -> List[str]:
    return [item for item in gather_items(root) if isinstance(item, str)]


def import_item(item: Any, move: bool = False, reference: bool = False) -> Dict[str, Any]:
    from . import sequences

    if isinstance(item, sequences.FrameSequence):
        return sequences.import_sequence(item, move=move)
    return import_one(item, move=move, reference=reference)


def _dest_for(created_ts: float, name: str) -> str:
    stamp = datetime.fromtimestamp(created_ts)
    folder = os.path.join(originals_dir(), f"{stamp.year:04d}", f"{stamp.month:02d}")
    os.makedirs(folder, exist_ok=True)
    base, extension = os.path.splitext(name)
    candidate = os.path.join(folder, name)
    counter = 1
    while os.path.exists(candidate) or q1("SELECT id FROM media WHERE rel_path=?", (os.path.relpath(candidate, originals_dir()),)):
        candidate = os.path.join(folder, f"{base}-{counter}{extension}")
        counter += 1
    return candidate


def import_one(path: str, move: bool = False, reference: bool = False,
               as_kind: Optional[Tuple[str, str, str]] = None) -> Dict[str, Any]:
    name = os.path.basename(path)
    if as_kind is None and _lottie_json(path):
        as_kind = classify.LOTTIE_JSON
    kind, mime = (as_kind[0], as_kind[1]) if as_kind else classify.media_kind(name)
    if not kind:
        return {"status": "skipped-kind"}
    size = os.path.getsize(path)
    sha = sha256_of(path)
    existing = q1("SELECT id, trashed_ts FROM media WHERE sha256=? AND size=?", (sha, size))
    if existing:
        return {"status": "duplicate", "media_id": existing["id"], "trashed": existing["trashed_ts"] is not None}
    width = height = None
    duration = None
    exif_ts = None
    if classify.is_file_kind(kind):
        pass
    elif kind == "image":
        width, height, exif_ts = mediainfo.image_meta(path)
    elif kind == "audio":
        duration, exif_ts = mediainfo.audio_meta(path)
    elif classify.is_camera_raw_video(name):
        pass
    else:
        width, height, duration, exif_ts = mediainfo.video_meta(path)
        if width is None and mediainfo.sound_only(path):
            kind, mime = "audio", classify.audio_only_mime(name)
    if exif_ts:
        created_ts, created_src = exif_ts, "exif"
    else:
        created_ts, created_src = mediainfo.fs_created(path)
    if reference:
        dest = os.path.abspath(path)
        rel = dest
    else:
        dest = _dest_for(created_ts, name)
        if move:
            shutil.move(path, dest)
        else:
            shutil.copy2(path, dest)
        rel = os.path.relpath(dest, originals_dir())
    is_screenshot = 1 if kind == "image" and classify.looks_screenshot(name, mime, exif_ts is not None, width, height) else 0
    is_screen_rec = 1 if classify.looks_screen_recording(name, kind) else 0
    media_id = ex(
        """INSERT INTO media(sha256, rel_path, name, size, kind, mime, width, height, duration,
           created_ts, created_src, imported_ts, is_screenshot, is_screen_rec)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (sha, rel, os.path.basename(dest), size, kind, mime, width, height, duration,
         created_ts, created_src, time.time(), is_screenshot, is_screen_rec),
    )
    if reference:
        ex("UPDATE media SET referenced=1 WHERE id=?", (media_id,))
    ex("UPDATE media SET preview_state=? WHERE id=?", (0 if classify.is_file_kind(kind) else 1, media_id))
    if kind not in classify.VISUAL_KINDS or classify.is_camera_raw_video(name):
        ex("UPDATE media SET face_state=2, clip_state=2, ocr_text='' WHERE id=?", (media_id,))
    if classify.is_camera_raw_video(name):
        ex("UPDATE media SET subkind='camera_raw' WHERE id=?", (media_id,))
    if classify.is_file_kind(kind):
        subkind = as_kind[2] if as_kind else classify.subkind_of(name)
        app = subkind if kind == "project" else None
        ex("UPDATE media SET subkind=?, app_id=?, preview_state=0 WHERE id=?", (subkind, app, media_id))
    batch_id = getattr(_batch, "id", None)
    if batch_id:
        ex("UPDATE media SET batch_id=? WHERE id=?", (batch_id, media_id))
        ex("UPDATE import_batches SET imported=imported+1 WHERE id=?", (batch_id,))
    try:
        from . import metasvc

        metasvc.apply(media_id)
    except Exception:
        pass
    try:
        from . import xmpsvc

        xmpsvc.import_sidecar(media_id, path, dest)
    except Exception:
        pass
    if classify.is_file_kind(kind):
        from . import assetwork

        assetwork.kick()
    return {"status": "imported", "media_id": media_id, "id": media_id, "kind": kind, "rel_path": rel}


_batch = threading.local()


def begin_batch(source: str, label: str = "") -> int:
    batch_id = ex("INSERT INTO import_batches(started_ts, source, label) VALUES(?,?,?)", (time.time(), source, label or None))
    _batch.id = batch_id
    return batch_id


def end_batch() -> None:
    batch_id = getattr(_batch, "id", None)
    _batch.id = None
    if batch_id:
        ex("UPDATE import_batches SET finished_ts=? WHERE id=?", (time.time(), batch_id))
        ex("DELETE FROM import_batches WHERE id=? AND imported=0", (batch_id,))


def link_live(photo_id: int, video_id: int) -> bool:
    if not photo_id or not video_id or photo_id == video_id:
        return False
    photo = q1("SELECT id, kind, live_video_id FROM media WHERE id=?", (photo_id,))
    video = q1("SELECT id, kind, live_of FROM media WHERE id=?", (video_id,))
    if not photo or not video or photo["kind"] != "image" or video["kind"] != "video":
        return False
    if photo["live_video_id"] not in (None, video_id) or video["live_of"] not in (None, photo_id):
        return False
    ex("UPDATE media SET live_video_id=? WHERE id=?", (video_id, photo_id))
    ex("UPDATE media SET live_of=? WHERE id=?", (photo_id, video_id))
    return True


def abs_path(rel: str) -> str:
    return os.path.join(originals_dir(), rel)


def consolidate(media_id: int, move: bool = False):
    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    if row is None or not row["referenced"]:
        return row
    src = row["rel_path"]
    if not os.path.isfile(src):
        return None
    dest = _dest_for(row["created_ts"], os.path.basename(src))
    if move:
        shutil.move(src, dest)
    else:
        shutil.copy2(src, dest)
    rel = os.path.relpath(dest, originals_dir())
    ex("UPDATE media SET rel_path=?, referenced=0 WHERE id=?", (rel, media_id))
    return q1("SELECT * FROM media WHERE id=?", (media_id,))
