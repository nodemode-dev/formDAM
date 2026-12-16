import json
import logging
import os
import shutil
import subprocess
import sys
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from . import formportal_paths

logger = logging.getLogger(__name__)

SNAPSHOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "form_apps.json")
PORTAL = "formportal"


class NotOnAndroid(OSError):
    pass


CHANNELS = ("stable", "beta", "dev")


def _portal_root() -> Optional[str]:
    return str(formportal_paths.portal_root())


def _portal_program() -> Optional[str]:
    for channel in CHANNELS:
        found = formportal_paths.install_path(PORTAL, channel)
        if found is None or not found.exists() or not formportal_paths.is_portal_install(PORTAL, found):
            continue
        if found.suffix == ".app" and found.is_dir():
            inside = found / "Contents" / "MacOS" / PORTAL
            if inside.is_file():
                return str(inside)
            continue
        if found.is_dir():
            named = [p for p in sorted(found.iterdir()) if p.is_file() and p.stem.lower() == PORTAL and (os.access(p, os.X_OK) or p.suffix.lower() == ".exe")]
            if named:
                return str(named[0])
            continue
        if os.access(found, os.X_OK) or found.suffix.lower() == ".exe":
            return str(found)
    return None


def _products(path: str) -> List[Dict[str, Any]]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    found = data.get("products") if isinstance(data, dict) else None
    return [p for p in found or [] if isinstance(p, dict) and isinstance(p.get("id"), str)]


def _merge(base: Dict[str, Dict[str, Any]], extra: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    merged = dict(base)
    for product in extra:
        exts = [str(e).lower() for e in product.get("project_extensions") or [] if isinstance(e, str) and e.startswith(".")]
        known = merged.get(product["id"], {})
        if not exts and not known:
            continue
        merged[product["id"]] = {
            "id": product["id"],
            "name": str(product.get("name") or known.get("name") or product["id"]),
            "identifier": product.get("identifier") or known.get("identifier"),
            "project_extensions": sorted(set(known.get("project_extensions", [])) | set(exts)),
            "source": "registry" if exts else known.get("source", "registry"),
        }
    return merged


@lru_cache(maxsize=4)
def _registry(portal_catalog: Optional[str], stamp: float) -> Dict[str, Dict[str, Any]]:
    base = _merge({}, _products(SNAPSHOT))
    if portal_catalog and stamp:
        base = _merge(base, _products(portal_catalog))
    return base


def registry() -> Dict[str, Dict[str, Any]]:
    root = _portal_root()
    catalog = os.path.join(root, "catalog", "apps.json") if root else None
    try:
        stamp = os.path.getmtime(catalog) if catalog else 0.0
    except OSError:
        stamp = 0.0
    return _registry(catalog, stamp)


def extension_map() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for app_id, app in sorted(registry().items()):
        for ext in app["project_extensions"]:
            out.setdefault(ext, app_id)
    return out


def app_for_name(name: str) -> Optional[Dict[str, Any]]:
    ext = os.path.splitext(name)[1].lower()
    app_id = extension_map().get(ext)
    return registry().get(app_id) if app_id else None


def portal_binary() -> Optional[str]:
    override = os.environ.get("FORMPORTAL_BIN", "")
    if override:
        return override if os.path.isfile(override) else None
    found = shutil.which(PORTAL) or _portal_program()
    if found:
        return found
    if sys.platform == "darwin":
        bundled = "/Applications/FormPortal.app/Contents/MacOS/formportal"
        return bundled if os.path.isfile(bundled) else None
    return None


def open_plan(path: str, app: Dict[str, Any]) -> Tuple[str, List[str]]:
    if os.environ.get("FORMDAM_PLATFORM") == "android":
        raise NotOnAndroid(f"Not available on Android: formDAM cannot open a project in {app.get('name') or 'another app'} there")
    portal = portal_binary()
    if portal:
        return "formportal", [portal, "open-file", path]
    if sys.platform == "darwin" and app.get("identifier"):
        return "app", ["open", "-b", str(app["identifier"]), path]
    if sys.platform == "darwin":
        return "system", ["open", path]
    if os.name == "nt":
        return "system", []
    return "system", ["xdg-open", path]


def open_in_app(path: str, app: Dict[str, Any]) -> str:
    via, cmd = open_plan(path, app)
    try:
        if not cmd:
            os.startfile(path)  # type: ignore[attr-defined]
            return via
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return via
    except OSError as exc:
        logger.warning("open in %s failed: %s", app.get("name"), exc)
        raise
