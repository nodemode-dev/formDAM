from fastapi import APIRouter, HTTPException, Request

from ..db import q1
from ..services import classify, formapps
from .files import _path
from .guard import ensure_visible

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
    except OSError as exc:
        raise HTTPException(502, detail=f"{app['name']} could not be started") from exc
    return {"ok": True, "app": app["name"], "via": via}


@router.post("/media/{media_id}/previews/refresh")
def refresh_preview(media_id: int, request: Request):
    from ..services import assetwork

    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    ensure_visible(row, request)
    if not classify.is_file_kind(row["kind"]):
        raise HTTPException(415, detail="Only files with a generated preview refresh it")
    assetwork.requeue(media_id)
    return {"ok": True}
