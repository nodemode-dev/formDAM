import json
import os
from typing import Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
TEXTS = os.path.join(HERE, "licence_texts")
INDEX = os.path.join(TEXTS, "INDEX.json")
SOURCE_FILE = "SOURCE.txt"
Key = Tuple[str, str, str]
WHAT = {"crate": "The published crate", "python": "The distribution", "npm": "The npm package"}


def load_index(path: str = INDEX) -> Dict[Key, dict]:
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        packages = json.load(handle)["packages"]
    return {(p["ecosystem"], p["name"], p["version"]): p for p in packages}


def _origin(source: dict) -> str:
    urls = ", ".join(source.get("urls", []))
    if source.get("kind") == "reconstructed":
        holders = "; ".join(source.get("holders", [])) or "none named"
        return (f"reconstructed from the SPDX {' / '.join(source.get('spdx', []))} text "
                f"(spdx/license-list-data {source.get('spdx_ref')}, {urls}) with the holders taken from the "
                f"{source.get('holders_from', 'package metadata')} ({holders}), as no licence file exists upstream")
    return f"from the upstream repository: {urls}"


def note(kind: str, package: dict) -> str:
    folder = f"setup/licence_texts/{package['folder']}"
    return (f"{WHAT.get(kind, 'The package')} carries no licence file; the text below is "
            f"{_origin(package['source'])}. A copy and its SOURCE.txt are in {folder}.")


def files(package: dict, root: str = TEXTS) -> List[Tuple[str, str]]:
    folder = os.path.join(root, package["folder"])
    picked = []
    for name in sorted(package["files"]):
        if name == SOURCE_FILE:
            continue
        with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as handle:
            picked.append((name, handle.read().rstrip("\n") + "\n"))
    return picked


def lookup(index: Dict[Key, dict], kind: str, name: str, version: str) -> Optional[dict]:
    return index.get((kind, name, version))
