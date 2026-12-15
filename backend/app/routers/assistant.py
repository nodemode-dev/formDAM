import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ..security import shell_allowed, window_allowed
from ..services import providers

router = APIRouter()

SYSTEM = ("You are the assistant inside formDAM, a local photo and asset library. You act only by calling run_command "
          "with one of the command ids you were given; each call does what the menu item of that name does in the "
          "window. Call a command only when the person asked for that action. Answer in a few plain sentences.")


def _window_only(request: Request) -> None:
    if not (window_allowed(request) or shell_allowed(request) or os.environ.get("FORMDAM_AUTOMATION") == "1"):
        raise HTTPException(403, detail="Provider keys can only be changed from the formDAM window")


def _view() -> Dict[str, Any]:
    data = providers.load()
    return {"providers": data, "assistant": providers.assistant(), "keys": providers.key_views(data),
            "presets": [p.id for p in providers.PRESETS]}


@router.get("/providers")
def providers_get():
    return _view()


class ProvidersIn(BaseModel):
    providers: Optional[Dict[str, Any]] = None
    assistant_enabled: Optional[bool] = None


@router.put("/providers")
def providers_put(body: ProvidersIn):
    try:
        providers.save(providers.normalised(body.providers) if body.providers is not None else None, body.assistant_enabled)
    except providers.ProviderError as exc:
        raise HTTPException(400, detail=str(exc))
    return _view()


class KeyIn(BaseModel):
    key: str = Field(max_length=4096)


@router.put("/providers/{pid}/key")
def provider_key_put(pid: str, body: KeyIn, request: Request):
    _window_only(request)
    try:
        kept = providers.key_set(pid, body.key)
    except providers.ProviderError as exc:
        raise HTTPException(400, detail=str(exc))
    return {"kept": kept, **_view()}


@router.delete("/providers/{pid}/key")
def provider_key_delete(pid: str, request: Request):
    _window_only(request)
    try:
        providers.key_clear(pid)
    except providers.ProviderError as exc:
        raise HTTPException(400, detail=str(exc))
    return _view()


@router.get("/providers/{pid}/models")
def provider_models(pid: str):
    p = providers.find(providers.load(), pid)
    if p is None:
        raise HTTPException(404, detail="No such provider")
    try:
        return {"models": providers.models(p)}
    except providers.ProviderError as exc:
        raise HTTPException(502, detail=str(exc))


class ToolIn(BaseModel):
    name: str = Field(max_length=64)
    description: str = Field(max_length=16000)
    schema_: Dict[str, Any] = Field(alias="schema")


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=8000)
    tools: List[ToolIn] = Field(max_length=8)


class AnswerIn(BaseModel):
    results: Dict[str, str]


def _enabled() -> None:
    if not providers.assistant()["enabled"]:
        raise HTTPException(409, detail="The assistant is off. Turn it on in Settings > Providers.")


@router.post("/assistant")
def assistant_ask(body: AskIn):
    _enabled()
    tools = [{"name": t.name, "description": t.description, "schema": t.schema_} for t in body.tools]
    try:
        tid, text, calls = providers.begin(body.question, SYSTEM, tools)
    except providers.ProviderError as exc:
        raise HTTPException(502, detail=str(exc))
    return {"id": tid, "text": text, "calls": calls}


@router.post("/assistant/{tid}")
def assistant_answer(tid: str, body: AnswerIn):
    _enabled()
    try:
        text, calls = providers.resume(tid, body.results)
    except providers.ProviderError as exc:
        raise HTTPException(502, detail=str(exc))
    return {"id": tid, "text": text, "calls": calls}


@router.delete("/assistant/{tid}")
def assistant_end(tid: str):
    providers.end(tid)
    return {"ok": True}
