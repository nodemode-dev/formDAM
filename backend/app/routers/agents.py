import os

from fastapi import APIRouter, HTTPException, Request

from ..security import shell_allowed, window_allowed
from ..services import agents

router = APIRouter()


@router.get("/agents")
def agents_list():
    return agents.listing()


@router.post("/agents/{agent_id}/start")
def agents_start(agent_id: str, request: Request):
    if not (window_allowed(request) or shell_allowed(request) or os.environ.get("FORMDAM_AUTOMATION") == "1"):
        raise HTTPException(403, detail="Agent programs can only be started from the formDAM window")
    try:
        return agents.start(agent_id)
    except agents.AgentError as exc:
        raise HTTPException(exc.status, detail=str(exc))
