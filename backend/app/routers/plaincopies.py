from fastapi import APIRouter, HTTPException, Request

from .. import jobs, vaultcrypt
from ..services import plainscan, vaultrefs
from .guard import require_vault

router = APIRouter()


@router.get("/vault/plain-copies")
def plain_copies(request: Request):
    require_vault(request)
    return {"items": plainscan.listing(), "folders": len(plainscan.roots())}


@router.post("/vault/plain-copies/scan", status_code=202)
def scan_plain_copies(request: Request):
    require_vault(request)
    return {"job_id": jobs.start("plainscan", plainscan.scan)}


@router.post("/vault/plain-copies/{copy_id}/move")
def move_plain_copy(copy_id: int, request: Request):
    require_vault(request)
    try:
        return plainscan.move(copy_id)
    except vaultcrypt.Locked:
        raise HTTPException(401, detail="Unlock the vault again to check this file against its vault copy")
    except (plainscan.NotMovable, vaultrefs.OriginalKept) as exc:
        raise HTTPException(409, detail=str(exc))


@router.post("/vault/plain-copies/{copy_id}/ignore")
def ignore_plain_copy(copy_id: int, request: Request):
    require_vault(request)
    if not plainscan.ignore(copy_id):
        raise HTTPException(404, detail="No such file in the list")
    return {"ok": True}
