import json
import zipfile
from typing import Any, Dict, Optional, Tuple

from . import cards
from .assetkinds import Extract

MAX_JSON = 64 * 1024 * 1024
MAX_INLINE = 64 * 1024 * 1024
MAX_ASSETS = 2000
LOTTIE_KEYS = ("v", "fr", "ip", "op", "w", "h", "layers")


def looks_lottie(data: Any) -> bool:
    return isinstance(data, dict) and all(key in data for key in LOTTIE_KEYS) and isinstance(data.get("layers"), list)


def sniff(path: str) -> bool:
    try:
        with open(path, "rb") as handle:
            head = handle.read(4096)
    except OSError:
        return False
    if not head.lstrip().startswith(b"{") or b'"layers"' not in head and b'"fr"' not in head:
        return False
    return load_path(path)[0] is not None


def _from_zip(source: Any) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    from . import zipsafe

    budget = zipsafe.Budget(total_cap=MAX_JSON * 2 + MAX_INLINE, member_cap=MAX_JSON)
    with zipfile.ZipFile(source) as archive:
        infos = [i for i in zipsafe.members(archive, budget) if i.filename.lower().endswith(".json")]
        manifest: Dict[str, Any] = {}
        named = next((i for i in infos if i.filename.lower() == "manifest.json"), None)
        try:
            if named is not None:
                try:
                    manifest = json.loads(zipsafe.read_member(archive, named, budget))
                except ValueError:
                    manifest = {}
            for info in infos:
                if info.filename.lower().startswith("animations/"):
                    try:
                        data = json.loads(zipsafe.read_member(archive, info, budget))
                    except zipsafe.ArchiveTooLarge:
                        raise
                    except ValueError:
                        continue
                    if looks_lottie(data):
                        inlined = _inline_images(archive, data, budget)
                        return inlined, manifest if isinstance(manifest, dict) else {}
        except zipsafe.ArchiveTooLarge:
            return None, {}
    return None, {}


def _inline_images(archive: zipfile.ZipFile, data: Dict[str, Any], budget: Any) -> Optional[Dict[str, Any]]:
    import base64
    import posixpath

    from . import zipsafe

    names = {i.filename: i for i in archive.infolist()}
    raw_assets = data.get("assets") or []
    if len(raw_assets) > MAX_ASSETS:
        return None
    encoded: Dict[str, str] = {}
    inlined = 0
    assets = []
    for asset in raw_assets:
        if isinstance(asset, dict) and asset.get("p") and not str(asset["p"]).startswith("data:"):
            member = posixpath.normpath(posixpath.join(str(asset.get("u") or "images/").lstrip("/"), str(asset["p"])))
            info = names.get(member) or names.get(f"images/{posixpath.basename(str(asset['p']))}")
            if info is not None:
                if info.filename not in encoded:
                    if inlined + info.file_size > MAX_INLINE:
                        return None
                    try:
                        body = zipsafe.read_member(archive, info, budget)
                    except zipsafe.ArchiveTooLarge:
                        return None
                    inlined += len(body)
                    if inlined > MAX_INLINE:
                        return None
                    kind = "png" if info.filename.lower().endswith(".png") else "jpeg"
                    encoded[info.filename] = f"data:image/{kind};base64,{base64.b64encode(body).decode('ascii')}"
                asset = {**asset, "u": "", "p": encoded[info.filename], "e": 1}
        assets.append(asset)
    return {**data, "assets": assets}


def load_bytes(raw: bytes) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    import io

    if raw[:2] == b"PK":
        try:
            return _from_zip(io.BytesIO(raw))
        except zipfile.BadZipFile:
            return None, {}
    try:
        data = json.loads(raw[:MAX_JSON])
    except ValueError:
        return None, {}
    return (data, {}) if looks_lottie(data) else (None, {})


def load_path(path: str) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    try:
        with open(path, "rb") as handle:
            return load_bytes(handle.read(MAX_JSON + 1))
    except OSError:
        return None, {}


def sanitise(data: Dict[str, Any]) -> Dict[str, Any]:
    assets = []
    for asset in data.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        if "p" in asset and not str(asset.get("p", "")).startswith("data:"):
            assets.append({k: v for k, v in asset.items() if k not in ("p", "u")} | {"p": "", "u": "", "e": 1})
        else:
            assets.append({k: v for k, v in asset.items() if k != "u"} | ({"u": ""} if "p" in asset else {}))
    return {**data, "assets": assets}


def facts(data: Dict[str, Any]) -> Dict[str, Any]:
    rate = float(data.get("fr") or 0)
    frames = max(0.0, float(data.get("op") or 0) - float(data.get("ip") or 0))
    return {"version": str(data.get("v", ""))[:20], "width": int(data.get("w") or 0), "height": int(data.get("h") or 0),
            "rate": round(rate, 3), "frames": int(frames), "duration": round(frames / rate, 3) if rate else None,
            "layers": len(data.get("layers") or []), "assets": len(data.get("assets") or []),
            "name": str(data.get("nm") or "")[:200]}


def extract(path: str, row: Dict[str, Any]) -> Extract:
    data, manifest = load_path(path)
    if data is None:
        return Extract(meta={"error": "No Lottie animation in this file"})
    meta = {**facts(data), "container": "dotLottie" if path.lower().endswith(".lottie") else "JSON"}
    if manifest.get("generator"):
        meta["generator"] = str(manifest["generator"])[:100]
    lines = [f"{meta['width']} x {meta['height']}", f"{meta['frames']} frames at {meta['rate']} fps"]
    return Extract(meta=meta, title=meta["name"] or None, width=meta["width"] or None, height=meta["height"] or None,
                   duration=meta["duration"], pages=meta["frames"],
                   preview=cards.kind_card("Lottie", [meta["name"] or row.get("name", ""), *lines], "lottie"))
