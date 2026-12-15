import io
import os
import secrets
import subprocess

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from ..config import cache_dir
from ..db import q1
from ..dedup.visual import ffmpeg_path
from ..services import assetstore, assetwork, classify, docres, formapps, libraryfs
from .files import _path
from .guard import ensure_visible
from .revalidate import NO_STORE, REVALIDATE, must_not_store, revalidated_file

router = APIRouter()


@router.get("/form-apps")
def form_apps():
    apps = sorted(formapps.registry().values(), key=lambda app: app["name"].lower())
    return {"apps": apps, "portal": formapps.portal_binary() is not None}


@router.post("/media/{media_id}/open-in-app")
def open_in_app(media_id: int, request: Request):
    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    ensure_visible(row, request)
    if row["kind"] != "project":
        raise HTTPException(415, detail="Only Form project files open in their app")
    app = formapps.registry().get(row["app_id"] or "") or formapps.app_for_name(row["name"])
    if app is None:
        raise HTTPException(404, detail="No Form app is known for this file type")
    path = _path(media_id, request)
    try:
        via = formapps.open_in_app(path, app)
    except formapps.NotOnAndroid as exc:
        raise HTTPException(501, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(502, detail=f"{app['name']} could not be started") from exc
    return {"ok": True, "app": app["name"], "via": via}


@router.post("/media/{media_id}/previews/refresh")
def refresh_preview(media_id: int, request: Request):
    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    ensure_visible(row, request)
    if not classify.is_file_kind(row["kind"]):
        raise HTTPException(415, detail="Only files with a generated preview refresh it")
    assetwork.requeue(media_id)
    return {"ok": True}


PLAY_VER = 1
PLAY_TIMEOUT = 3600


def play_path(media_id: int) -> str:
    folder = os.path.join(cache_dir(), "play")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"{media_id}_v{PLAY_VER}.webm")


def play_command(binary: str, src: str, out: str) -> list:
    return [binary, "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-map", "0:v:0", "-map", "0:a:0?",
            "-vf", "scale='min(1280,iw)':-2", "-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8",
            "-b:v", "2500k", "-c:a", "libopus", "-b:a", "128k", "-f", "webm", out]


@router.get("/media/{media_id}/play")
def media_play(media_id: int, request: Request):
    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    ensure_visible(row, request)
    if row["kind"] != "video" or row["subkind"] == "camera_raw":
        raise HTTPException(415, detail="Only videos ffmpeg can decode have a playable copy")
    if must_not_store(row):
        raise HTTPException(409, detail="Protected videos play from the original only")
    binary = ffmpeg_path()
    if not binary:
        raise HTTPException(409, detail="ffmpeg is needed to play this format")
    src = libraryfs.abs_path(row["rel_path"])
    if not os.path.isfile(src):
        raise HTTPException(404, detail="Original file missing on disk")
    out = play_path(media_id)
    if not os.path.isfile(out):
        tmp = f"{out}.{secrets.token_hex(4)}.part"
        try:
            done = subprocess.run(play_command(binary, src, tmp), capture_output=True, timeout=PLAY_TIMEOUT)
            if done.returncode != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
                raise HTTPException(500, detail="ffmpeg could not make a playable copy of this video")
            os.replace(tmp, out)
            if not assetstore.keep_if_plain(media_id, out):
                raise HTTPException(409, detail="This item was protected while it was prepared")
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(504, detail="Making a playable copy took too long") from exc
        finally:
            assetstore.discard(tmp)
    return revalidated_file(request, out, "video/webm")


def _resource_row(media_id: int, request: Request, subkind: str):
    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    ensure_visible(row, request)
    if row["kind"] != "resource" or row["subkind"] != subkind:
        raise HTTPException(415, detail=f"This item is not a {subkind} resource")
    return row


def _original_bytes(row) -> bytes:
    from .. import vaultcrypt

    sealed = vaultcrypt.opener(row)
    if sealed is not None:
        if sealed.size > assetstore.MAX_READ:
            raise HTTPException(404, detail="Original file missing on disk or too large to read here")
        return sealed.read_all()
    path = libraryfs.abs_path(row["rel_path"])
    data = assetstore.read_capped(path)
    if data is None:
        raise HTTPException(404, detail="Original file missing on disk or too large to read here")
    return data


def _json_response(body, guarded: bool) -> JSONResponse:
    return JSONResponse(body, headers={"Cache-Control": NO_STORE if guarded else REVALIDATE})


@router.get("/media/{media_id}/lottie")
def media_lottie(media_id: int, request: Request):
    from ..services import lottieres

    row = _resource_row(media_id, request, "lottie")
    try:
        data, _ = lottieres.load_bytes(_original_bytes(row))
        clean = lottieres.sanitise(data) if data is not None else None
    except HTTPException:
        raise
    except Exception:
        clean = None
    if clean is None:
        raise HTTPException(422, detail="No Lottie animation in this file")
    return _json_response(clean, must_not_store(row))


@router.get("/media/{media_id}/cues")
def media_cues(media_id: int, request: Request):
    from ..services import captionres

    row = _resource_row(media_id, request, "caption")
    guarded = must_not_store(row)
    cues = None if guarded else assetstore.load_json(media_id, "cues")
    if cues is None:
        cues, _ = captionres.parse(_original_bytes(row)[: captionres.MAX_BYTES].decode("utf-8", "replace"))
    return _json_response({"cues": cues}, guarded)


PAGE_SIZES = (768, 1536)


@router.get("/media/{media_id}/page/{index}")
def media_page(media_id: int, index: int, request: Request, w: int = 1536):
    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    ensure_visible(row, request)
    if row["kind"] != "document" or row["subkind"] != "pdf":
        raise HTTPException(415, detail="Only PDF documents have page images")
    size = PAGE_SIZES[0] if w <= PAGE_SIZES[0] else PAGE_SIZES[1]
    if index < 0 or (row["pages"] is not None and index >= row["pages"]):
        raise HTTPException(404, detail="No such page")
    guarded = must_not_store(row)
    cached = assetstore.extra_path(media_id, f"page{index}_{size}", "webp")
    if not guarded and os.path.isfile(cached):
        return revalidated_file(request, cached, "image/webp")
    source = _original_bytes(row) if guarded else libraryfs.abs_path(row["rel_path"])
    try:
        img = docres.render_page(source, index, size)
    except Exception as exc:
        raise HTTPException(422, detail="This page could not be drawn") from exc
    if img is None:
        raise HTTPException(404, detail="No such page")
    if guarded:
        out = io.BytesIO()
        img.save(out, "WEBP", quality=82)
        return Response(out.getvalue(), media_type="image/webp", headers={"Cache-Control": NO_STORE})
    saved = assetstore.save_image(media_id, img, cached, size)
    if saved is None:
        raise HTTPException(409, detail="This item was protected while it was prepared")
    return revalidated_file(request, saved, "image/webp")


@router.get("/media/{media_id}/mesh")
def media_mesh(media_id: int, request: Request):
    from ..services import modelres

    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    ensure_visible(row, request)
    if row["kind"] != "model":
        raise HTTPException(415, detail="Only 3D models have a mesh")
    guarded = must_not_store(row)
    mesh = None if guarded else assetstore.load_json(media_id, "mesh")
    if mesh is None and guarded and (row["size"] or 0) <= modelres.REQUEST_READ:
        try:
            mesh = modelres.mesh_from_bytes(_original_bytes(row), (row["subkind"] or "").lower())
        except HTTPException:
            raise
        except Exception:
            mesh = None
    if mesh is None:
        raise HTTPException(404, detail="No viewable mesh for this model")
    return _json_response(mesh, guarded)
