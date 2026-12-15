"""The engine inside the Android app (contract C5): Chaquopy imports this module and calls start(), which serves the
same FastAPI app as the desktop engine on 127.0.0.1 in a background thread and returns its address and the window key.
The Kotlin shell opens the window with that key, as the desktop shell does."""

import importlib
import logging
import os
import secrets
import socket
import threading
import time
from pathlib import Path

START_LIMIT = 120.0
PROGRAMS = ("ffmpeg", "ffprobe")
_HELD: dict = {}


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _environment(home: str, native: str) -> Path:
    data = Path(home) / "formDAM"
    resources = Path(importlib.import_module("formdam_res").__file__).resolve().parent
    os.environ["HOME"] = home
    os.environ["FORMDAM_PLATFORM"] = "android"
    os.environ["FORMDAM_CONFIG"] = str(data / "config")
    os.environ["FORMDAM_LIBRARY"] = str(data / "library")
    os.environ["FORMDAM_MODELS"] = str(data / "models")
    os.environ["FORMDAM_DIST"] = str(resources / "frontend_dist")
    os.environ["FORMDAM_NOTICES"] = str(resources / "THIRD-PARTY-NOTICES.txt")
    os.environ.setdefault("TMPDIR", str(Path(home) / "tmp"))
    for program in PROGRAMS:
        found = Path(native) / f"lib{program}.so" if native else None
        if found is not None and found.is_file():
            os.environ[f"FORMDAM_{program.upper()}"] = str(found)
    for folder in (data / "config", data / "library", data / "models", Path(os.environ["TMPDIR"])):
        folder.mkdir(parents=True, exist_ok=True)
    return data


def start(home: str, native: str = "", secret_key=None) -> str:
    """secret_key: the data key FormSecretKey.load unwrapped with the Android Keystore. It stays in this process; it is
    never put in os.environ or handed to another program."""
    if _HELD.get("address"):
        return _HELD["address"]
    if secret_key is None:
        raise RuntimeError("the app gave the engine no data key from the Android Keystore, so saved keys cannot be opened")
    port = _free_port()
    data = _environment(home, native)

    from app.services import keys

    keys.start(android_key=bytes(secret_key))
    os.environ["FORMDAM_SHELL_KEY"] = secrets.token_hex(32)

    import uvicorn

    from app import android_guard, security
    from app.main import app

    log = logging.getLogger("formdam")
    gone = [m["package"] for m in android_guard.missing()]
    if gone:
        log.info("android: not carried, so their features say they are not available: %s", ", ".join(gone))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, loop="asyncio", http="h11", ws="none",
                                           lifespan="on", log_level="info", access_log=False, timeout_graceful_shutdown=2))
    failure: list = []

    def serve() -> None:
        try:
            server.run()
        except BaseException as error:
            failure.append(error)
            log.exception("the engine stopped on an error")

    thread = threading.Thread(target=serve, name="formdam-engine", daemon=True)
    thread.start()
    deadline = time.monotonic() + START_LIMIT
    while not server.started:
        if failure or not thread.is_alive():
            raise RuntimeError(f"the engine stopped before it served: {failure[0] if failure else 'no reason given'}")
        if time.monotonic() > deadline:
            raise RuntimeError(f"the engine did not start within {int(START_LIMIT)} seconds")
        time.sleep(0.05)
    log.info("android engine serving on 127.0.0.1:%s with data in %s", port, data)
    _HELD.update(server=server, thread=thread, address=f"http://127.0.0.1:{port}\n{security.LAUNCH_KEY}")
    return _HELD["address"]


def wait() -> None:
    thread = _HELD.get("thread")
    if thread is not None:
        thread.join()
    _HELD.pop("address", None)


def stop() -> None:
    server = _HELD.get("server")
    if server is not None:
        server.should_exit = True
