"""Provider keys through the family's shared store (app/form_secrets.py, CONTRACTS.md C5).

start() runs once when the engine starts, before any key is read. formDAM kept no provider keys before 1.35.0, so
there is nothing earlier to move into the store.
"""

from typing import Optional

from .. import form_secrets, key_index, libraries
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
    return key_index.get(name)


def put(name: str, value: str) -> None:
    ready()
    if value:
        key_index.put(name, value)
    else:
        key_index.delete(name)


def saved(name: str) -> tuple[bool, str]:
    """Whether a key is kept and its last four characters, answered from keys.json without reading a key."""
    ready()
    return key_index.summary(name)


def look_again() -> None:
    """For the providers page: lists the keys an earlier formDAM saved, should the key store have refused before."""
    try:
        ready()
        key_index.adopt()
    except (SecretsError, OSError):
        pass


def kept() -> str:
    ready()
    return "keychain" if form_secrets.where()["store"] == "system" else "file"
