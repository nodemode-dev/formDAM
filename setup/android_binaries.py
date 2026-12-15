"""Puts the formai-binaries programs the Android app runs into the APK's jniLibs at build time (contract C5): Android
runs nothing an app downloaded, so FFmpeg and ffprobe ship inside the APK as lib<name>.so executables, started from
the app's native library folder.

  python3 setup/android_binaries.py --out android/staged/jniLibs/arm64-v8a --notices android/staged/python

The archive comes from the formai-binaries release the engine's record names (backend/app/ffmpeg_record.py), with the
triple aarch64-linux-android, and every file is checked against the record's SHA-256 before use. Exit 3 when the record
has no Android build yet; setup/build_android decides whether that stops the build.
"""
import argparse
import hashlib
import importlib.util
import io
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRIPLE = "aarch64-linux-android"
SOURCES = ("https://github.com/nodemode-dev/formai-binaries/releases/download", "https://github.com/nodemode-dev/formcut-binaries/releases/download")
PROGRAMS = ("ffmpeg", "ffprobe")
DOCUMENTS = ("LGPL-2.1.txt", "THIRD-PARTY-NOTICES.txt", "ffmpeg-licence.json")


def record():
    spec = importlib.util.spec_from_file_location("ffmpeg_record", ROOT / "backend" / "app" / "ffmpeg_record.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.RELEASE, module.FILES


def fetch(release: str) -> bytes:
    last = None
    for base in SOURCES:
        url = f"{base}/ffmpeg-{release}/ffmpeg-lgpl-{release}-{TRIPLE}.tar.gz"
        try:
            with urllib.request.urlopen(url, timeout=300) as r:
                return r.read()
        except OSError as err:
            last = err
    raise SystemExit(f"could not download the {TRIPLE} FFmpeg of release {release}: {last}")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--notices", required=True, type=Path)
    args = parser.parse_args()
    release, files = record()
    pins = files.get(TRIPLE)
    if not pins:
        print(f"formai-binaries has no {TRIPLE} release of ffmpeg yet; publish it first")
        return 3
    with tempfile.TemporaryDirectory(prefix="formdam-android-binaries-") as temp:
        with tarfile.open(fileobj=io.BytesIO(fetch(release)), mode="r:gz") as archive:
            archive.extractall(temp, filter="data")
        root = next(p for p in Path(temp).iterdir() if p.is_dir())
        for name, sha in pins:
            if digest(root / name) != sha:
                raise SystemExit(f"{name} does not match the record's SHA-256; not used")
        args.out.mkdir(parents=True, exist_ok=True)
        for name, _sha in pins:
            source = root / name
            program = next((p for p in PROGRAMS if name == f"{p}-{TRIPLE}"), None)
            if program:
                target = args.out / f"lib{program}.so"
            elif name.endswith(".so"):
                target = args.out / Path(name).name
            else:
                raise SystemExit(f"{name}: a library jniLibs cannot carry (its name must end in .so)")
            shutil.copy2(source, target)
            target.chmod(0o755)
        args.notices.mkdir(parents=True, exist_ok=True)
        for doc in DOCUMENTS:
            if (root / doc).is_file():
                shutil.copy2(root / doc, args.notices / f"ffmpeg-{doc}")
    print(f"ffmpeg {release} for {TRIPLE}: placed in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
