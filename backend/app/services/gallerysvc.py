import hashlib
import os
import subprocess
import tempfile
from typing import Any, Dict, List, Optional

from ..config import cache_dir
from ..db import q1
from . import classify, thumbs

FLATTEN_MARK = "flatten"
SHAREABLE = "m.trashed_ts IS NULL AND m.private=0 AND m.hidden=0 AND m.live_of IS NULL"


def _shareable_ids(ids: List[int]) -> List[int]:
    from .. import vaultcrypt

    out = []
    for media_id in ids:
        row = q1(f"SELECT m.* FROM media m WHERE m.id=? AND {SHAREABLE}", (media_id,))
        if row is None or vaultcrypt.protected(row) or vaultcrypt.is_vaulted(media_id):
            continue
        out.append(media_id)
    return out



def _timed_variants(row, strip: bool) -> List[List[str]]:
    if row["kind"] != "audio":
        tail = ["-map_metadata", "-1"] if strip else []
        return [["-map", "0:v:0", "-map", "0:a?", "-dn", "-c", "copy", *tail]]
    if not strip:
        return [["-map", "0:a:0", "-map", "1:v?", "-dn", "-c", "copy"]]
    from .packagesvc import audio_clean_streams

    return [[*streams, "-dn", "-map_metadata", "-1"] for streams in audio_clean_streams(cover_input=1)]


def _cut_timed(ff: str, row, src: str, tmp: str, strip: bool) -> bool:
    head = [ff, "-y", "-v", "error"]
    if row["trim_in"] is not None:
        head += ["-ss", f"{float(row['trim_in']):.3f}"]
    if row["trim_out"] is not None:
        head += ["-to", f"{float(row['trim_out']):.3f}"]
    head += ["-i", src]
    if row["kind"] == "audio":
        head += ["-i", src]
    for variant in _timed_variants(row, strip):
        done = subprocess.run([*head, *variant, tmp], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=600)
        if done.returncode == 0 and os.path.isfile(tmp) and os.path.getsize(tmp) > 0:
            return True
    try:
        os.unlink(tmp)
    except OSError:
        pass
    return False


def _refusal(row, flatten: bool) -> str:
    tag = "flat" if flatten else "noloc"
    return os.path.join(cache_dir(), "share", f"{row['id']}_{row['sha256'][:12]}_{tag}.refused")


def flattenable(row) -> bool:
    try:
        with open(_refusal(row, False), "r", encoding="utf-8") as handle:
            return handle.read() == FLATTEN_MARK
    except OSError:
        return False


def file_download(row, src: str, keep_location: bool, flatten: bool = False) -> Optional[str]:
    from . import filestrip

    if not os.path.isfile(src):
        return None
    if keep_location:
        return src
    folder = os.path.join(cache_dir(), "share")
    os.makedirs(folder, exist_ok=True)
    tag = "flat" if flatten else "noloc"
    out = os.path.join(folder, f"{row['id']}_{row['sha256'][:12]}_{tag}{os.path.splitext(row['name'])[1].lower()}")
    refused = _refusal(row, flatten)
    if os.path.isfile(refused):
        return None
    if not os.path.isfile(out):
        tmp = f"{out}.part"
        try:
            filestrip.strip_file(row, src, tmp, flatten=flatten)
        except (filestrip.LocationRemains, OSError, ValueError) as exc:
            with open(refused, "w", encoding="utf-8") as handle:
                handle.write(FLATTEN_MARK if isinstance(exc, filestrip.FlattenAvailable) else "")
            return None
        os.replace(tmp, out)
    return out


def download_path(share, media_id: int, flatten: bool = False) -> Optional[str]:
    from . import libraryfs

    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    src = libraryfs.abs_path(row["rel_path"])
    if classify.is_file_kind(row["kind"]):
        return file_download(row, src, bool(share["include_location"]) and not row["location_hidden"], flatten)
    timed = row["kind"] in ("video", "audio")
    trimmed = timed and (row["trim_in"] is not None or row["trim_out"] is not None)
    if share["include_location"] and not row["location_hidden"] and not row["edit_json"] and not trimmed:
        return src
    folder = os.path.join(cache_dir(), "share")
    os.makedirs(folder, exist_ok=True)
    stamp = hashlib.sha1(f"{row['edit_json'] or ''}|{row['edited_ts'] or 0}|{share['include_location']}|{row['location_hidden']}|{row['trim_in']}|{row['trim_out']}".encode()).hexdigest()[:12]
    if timed:
        out = os.path.join(folder, f"{media_id}_{stamp}{os.path.splitext(row['name'])[1].lower() or '.mp4'}")
        if not os.path.isfile(out):
            from ..dedup.visual import ffmpeg_path

            ff = ffmpeg_path()
            if not ff:
                return None
            tmp = out + ".part" + os.path.splitext(out)[1]
            if not _cut_timed(ff, row, src, tmp, not share["include_location"] or bool(row["location_hidden"])):
                return None
            os.replace(tmp, out)
        return out
    out = os.path.join(folder, f"{media_id}_{stamp}.jpg")
    if not os.path.isfile(out):
        from ..routers.render import render_image

        img, _ = render_image(row, 100000)
        if img is None:
            return None
        fd, tmp = tempfile.mkstemp(dir=folder, suffix=".jpg")
        os.close(fd)
        exif = gps_exif(row) if share["include_location"] else None
        if exif is not None:
            img.convert("RGB").save(tmp, "JPEG", quality=92, exif=exif)
        else:
            img.convert("RGB").save(tmp, "JPEG", quality=92)
        os.replace(tmp, out)
    return out


def gps_exif(row):
    if row["lat"] is None or row["lon"] is None or row["location_hidden"]:
        return None
    from PIL import Image
    from PIL.TiffImagePlugin import IFDRational

    def dms(value: float):
        value = abs(value)
        deg = int(value)
        minutes = int((value - deg) * 60)
        seconds = round(((value - deg) * 60 - minutes) * 60 * 1000)
        return (IFDRational(deg, 1), IFDRational(minutes, 1), IFDRational(seconds, 1000))

    exif = Image.Exif()
    gps = exif.get_ifd(0x8825)
    gps[1] = "N" if row["lat"] >= 0 else "S"
    gps[2] = dms(row["lat"])
    gps[3] = "E" if row["lon"] >= 0 else "W"
    gps[4] = dms(row["lon"])
    return exif


def _needs_flatten(ids: List[int], fake: Dict[str, Any]) -> List[Dict[str, Any]]:
    found = []
    for media_id in ids:
        row = q1("SELECT * FROM media WHERE id=?", (media_id,))
        if classify.is_file_kind(row["kind"]) and download_path(fake, media_id) is None and flattenable(row):
            found.append({"id": media_id, "name": row["name"]})
    return found


def web_gallery(ids: List[int], title: str, dest: str, include_location: bool, state: Dict[str, Any],
                flatten_pdfs: bool = False) -> None:
    import json
    import re
    import shutil

    from ..routers.render import render_image

    ok = _shareable_ids(ids)
    fake = {"include_location": int(include_location), "allow_download": 1}
    if not flatten_pdfs:
        pending = _needs_flatten(ok, fake)
        if pending:
            state["flattenable"] = pending
            state["message"] = f"{len(pending)} PDF{'s' if len(pending) != 1 else ''} can only be shared flattened to images"
            raise ValueError(state["message"])
    name = re.sub(r"[^\w .-]+", "", title).strip() or "Web Gallery"
    folder = os.path.join(dest, name)
    n = 1
    while os.path.exists(folder):
        n += 1
        folder = os.path.join(dest, f"{name} {n}")
    os.makedirs(os.path.join(folder, "photos"))
    os.makedirs(os.path.join(folder, "thumbs"))
    counts = {"written": 0, "skipped": len(ids) - len(ok)}
    state["counts"] = counts
    state["dest"] = folder
    entries = []
    for pos, media_id in enumerate(ok, start=1):
        row = q1("SELECT * FROM media WHERE id=?", (media_id,))
        stem = f"{pos:04d}"
        if row["kind"] in ("video", "audio") or classify.is_file_kind(row["kind"]):
            src = download_path(fake, media_id, flatten_pdfs and flattenable(row))
            if src is None:
                counts["skipped"] += 1
                continue
            full = f"photos/{stem}{os.path.splitext(src)[1]}"
            shutil.copy2(src, os.path.join(folder, full))
            thumb = thumbs.ensure_thumb(media_id, row["rel_path"], row["kind"], 768)
            if thumb:
                from PIL import Image

                Image.open(thumb).convert("RGB").save(os.path.join(folder, f"thumbs/{stem}.jpg"), "JPEG", quality=85)
        else:
            img, _ = render_image(row, 2048)
            if img is None:
                counts["skipped"] += 1
                continue
            full = f"photos/{stem}.jpg"
            exif = gps_exif(row) if include_location else None
            if exif is not None:
                img.convert("RGB").save(os.path.join(folder, full), "JPEG", quality=90, exif=exif)
            else:
                img.convert("RGB").save(os.path.join(folder, full), "JPEG", quality=90)
            img.thumbnail((640, 640))
            img.convert("RGB").save(os.path.join(folder, f"thumbs/{stem}.jpg"), "JPEG", quality=82)
        kind = "file" if classify.is_file_kind(row["kind"]) else row["kind"]
        entries.append({"full": full, "thumb": f"thumbs/{stem}.jpg", "kind": kind, "name": row["name"], "title": row["title"] or "", "caption": row["caption"] or ""})
        counts["written"] += 1
    data = json.dumps({"title": title, "items": entries}).replace("</", "<\\/")
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as handle:
        handle.write(GALLERY.replace("{{title}}", html_escape(title)).replace("{{data}}", data))


def html_escape(text: str) -> str:
    import html

    return html.escape(text or "")


GALLERY = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{title}}</title>
<style>
:root { --bg: #0d0d0f; --panel: #17171a; --text: #f2f2f4; --muted: #a0a0a8; --layer-viewer: 10; color-scheme: dark; }
@media (prefers-color-scheme: light) { :root { --bg: #f6f6f7; --panel: #ffffff; --text: #18181b; --muted: #5d5d66; color-scheme: light; } }
body { margin: 0; background: var(--bg); color: var(--text); font: 15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; }
h1 { font-size: 22px; margin: 20px 16px 12px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 4px; padding: 0 16px 40px; }
.grid a { display: block; aspect-ratio: 1; background: var(--panel); overflow: hidden; border-radius: 4px; }
.grid img { width: 100%; height: 100%; object-fit: cover; display: block; }
.view { position: fixed; inset: 0; z-index: var(--layer-viewer); background: rgba(0,0,0,.94); display: flex; align-items: center; justify-content: center; flex-direction: column; gap: 8px; }
.view[hidden] { display: none; }
.view img, .view video { max-width: 96vw; max-height: 86vh; object-fit: contain; }
.view p { color: #ddd; margin: 0; max-width: 90vw; text-align: center; }
.view button { position: absolute; top: 12px; font: inherit; padding: 6px 12px; border-radius: 999px; border: 1px solid #444; background: #1b1b1e; color: #eee; cursor: pointer; }
.close { right: 12px; } .prev { left: 12px; } .next { left: 100px; }
</style></head><body>
<h1>{{title}}</h1><div class="grid" id="grid"></div>
<div class="view" id="view" hidden><button class="prev" type="button">Previous</button><button class="next" type="button">Next</button><button class="close" type="button">Close</button><div id="stage"></div><p id="cap"></p></div>
<script>
const D = {{data}};
const grid = document.getElementById("grid"), view = document.getElementById("view"), stage = document.getElementById("stage"), cap = document.getElementById("cap");
let at = -1;
D.items.forEach((it, i) => { const a = document.createElement("a"); a.href = it.full; const img = document.createElement("img"); img.src = it.thumb; img.alt = it.title; img.loading = "lazy"; a.append(img); a.onclick = (e) => { e.preventDefault(); show(i); }; grid.append(a); });
function show(i) { if (i < 0 || i >= D.items.length) return; at = i; const it = D.items[i]; const timed = it.kind === "video" || it.kind === "audio"; const m = document.createElement(timed ? it.kind : "img"); m.src = it.kind === "file" ? it.thumb : it.full; if (timed) m.controls = true; const parts = [m]; if (it.kind === "file") { const a = document.createElement("a"); a.href = it.full; a.download = it.name; a.textContent = it.name; a.className = "file"; parts.push(a); } stage.replaceChildren(...parts); cap.textContent = [it.title, it.caption].filter(Boolean).join(" · "); view.hidden = false; }
view.querySelector(".close").onclick = () => { view.hidden = true; stage.replaceChildren(); };
view.querySelector(".prev").onclick = () => show(at - 1); view.querySelector(".next").onclick = () => show(at + 1);
document.addEventListener("keydown", (e) => { if (view.hidden) return; if (e.key === "Escape") view.querySelector(".close").onclick(); if (e.key === "ArrowLeft") show(at - 1); if (e.key === "ArrowRight") show(at + 1); });
</script></body></html>"""
