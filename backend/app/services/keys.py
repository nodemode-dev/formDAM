"""Provider keys through the family's shared store (app/form_secrets.py, CONTRACTS.md C5).

start() runs once when the engine starts, before any key is read. formDAM kept no provider keys before 1.35.0, so
there is nothing earlier to move into the store.
"""

from typing import Optional

from .. import form_secrets, libraries
from ..config import is_android

APP_ID = "formdam"
SecretsError = form_secrets.SecretsError
_started: dict = {"done": False}


def start(android_key=None) -> None:
    form_secrets.configure(APP_ID, libraries.config_dir(), android_key=android_key)
    _started["done"] = True


def ready() -> None:
    if _started["done"]:
        return
    if is_android():
        raise SecretsError("the app gave the engine no data key from the Android Keystore, so keys cannot be kept")
    start()


def get(name: str) -> Optional[str]:
    ready()
    return form_secrets.get(name)


def put(name: str, value: str) -> None:
    ready()
    if value:
        form_secrets.set(name, value)
    else:
        form_secrets.delete(name)


def kept() -> str:
    ready()
    return "keychain" if form_secrets.where()["store"] == "system" else "file"
