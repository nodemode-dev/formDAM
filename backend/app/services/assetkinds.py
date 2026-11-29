from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from PIL import Image


@dataclass(frozen=True)
class Extract:
    meta: Dict[str, Any] = field(default_factory=dict)
    pages: Optional[int] = None
    text: Optional[str] = None
    title: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None
    duration: Optional[float] = None
    created_ts: Optional[float] = None
    preview: Optional[Image.Image] = None
    extras: Dict[str, Any] = field(default_factory=dict)


Handler = Callable[[str, Dict[str, Any]], Extract]
_HANDLERS: Dict[str, Handler] = {}


def register(key: str, handler: Handler) -> None:
    _HANDLERS[key] = handler


def handler_for(kind: str, subkind: Optional[str]) -> Optional[Handler]:
    _load()
    return _HANDLERS.get(f"{kind}:{subkind}") or _HANDLERS.get(kind)


_loaded = {"done": False}


def _load() -> None:
    if _loaded["done"]:
        return
    _loaded["done"] = True
    from . import captionres, docres, fontres, modelres, lottieres, lutres, paletteres, projectfile, sequences

    register("project", projectfile.extract)
    register("sequence", sequences.extract)
    register("document", docres.extract)
    register("model", modelres.extract)
    register("resource:font", fontres.extract)
    register("resource:lut", lutres.extract)
    register("resource:caption", captionres.extract)
    register("resource:palette", paletteres.extract)
    register("resource:lottie", lottieres.extract)
