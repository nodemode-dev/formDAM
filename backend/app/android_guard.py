"""What the Android engine cannot carry (contract C5, group B).

Chaquopy publishes numpy, Pillow, cryptography, Brotli and pycryptodomex for Python 3.13 on arm64-v8a, the pure Python
packages install as they are, and setup/android_wheels.py builds pydantic-core. OpenCV, ONNX Runtime, rawpy, pi-heif,
pypdfium2, resvg_py and RapidOCR have no Android build for this Python, so the app does not carry them. formDAM already
checks most of them before use (the models' status, rawpy_available, render_svg); the places that import one directly
stop with ModuleNotFoundError, which the engine answers on Android with a plain 501 naming what is not available.
`available(name)` says whether a package is there."""

import importlib.util
from typing import Dict, List

from .config import is_android

FEATURES: Dict[str, str] = {
    "cv2": "face and pet recognition, Clean Up, lens corrections, retouching and the other editing steps that use OpenCV",
    "onnxruntime": "visual search, Look Up and the Clean Up models",
    "rawpy": "camera RAW files",
    "pi_heif": "HEIC and HEIF pictures",
    "pypdfium2": "PDF page pictures, PDF text in search and Flatten to Images",
    "resvg_py": "SVG pictures",
    "rapidocr_onnxruntime": "text found in photos",
}
MESSAGE = "Not available on Android: {what} need a package that has no Android build."


def available(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def missing() -> List[Dict[str, str]]:
    return [{"package": name, "feature": what, "message": MESSAGE.format(what=what)} for name, what in FEATURES.items() if not available(name)]


def install_handler(app) -> None:
    """On Android, a request that reaches a package the app does not carry is answered 501 with the plain sentence."""
    if not is_android():
        return
    from fastapi.responses import JSONResponse

    async def refused(_request, exc: ModuleNotFoundError):
        name = (exc.name or "").split(".")[0]
        if name in FEATURES:
            return JSONResponse({"detail": MESSAGE.format(what=FEATURES[name])}, status_code=501)
        return JSONResponse({"detail": "Internal Server Error"}, status_code=500)

    app.add_exception_handler(ModuleNotFoundError, refused)
