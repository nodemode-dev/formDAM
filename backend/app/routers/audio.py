import os
import secrets
import subprocess
import threading
from typing import Iterator, List

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ..config import cache_dir
from ..db import q1
from ..dedup.visual import ffmpeg_path
from ..services import libraryfs, waveform
from .guard import ensure_visible
from .revalidate import NO_STORE, REVALIDATE, must_not_store, revalidated_file

router = APIRouter()
LISTEN_VER = 1
LISTEN_TIMEOUT = 1800
STREAM_CHUNK = 256 * 1024


def _audio_row(media_id: int, request: Request):
    row = q1("SELECT * FROM media WHERE id=?", (media_id,))
    ensure_visible(row, request)
    if row["kind"] != "audio":
        raise HTTPException(415, detail="Only audio items have a waveform")
    return row


def _sealed_bytes(row) -> bytes:
    from .. import vaultcrypt

    sealed = vaultcrypt.opener(row)
    if sealed is None:
        raise HTTPException(404, detail="Original file missing on disk")
    return sealed.read_all()


@router.get("/media/{media_id}/waveform")
def media_waveform(media_id: int, request: Request, n: int = Query(waveform.PEAKS, ge=50, le=4000)):
    row = _audio_row(media_id, request)
    guarded = must_not_store(row)
    if guarded:
        peaks = waveform.decode(data=_sealed_bytes(row), duration=row["duration"])
    else:
        src = libraryfs.abs_path(row["rel_path"])
        if not os.path.isfile(src):
            raise HTTPException(404, detail="Original file missing on disk")
        peaks = waveform.cached(media_id, src, row["duration"])
    if not peaks:
        raise HTTPException(409, detail="This audio could not be decoded (ffmpeg is needed for this format)")
    body = {"id": media_id, "duration": row["duration"], "peaks": waveform.pool(peaks, n)}
    return JSONResponse(body, headers={"Cache-Control": NO_STORE if guarded else REVALIDATE})


def listen_path(media_id: int) -> str:
    folder = os.path.join(cache_dir(), "listen")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"{media_id}_v{LISTEN_VER}.flac")


def _transcode_cmd(binary: str, src: str, out: str) -> List[str]:
    return [binary, "-hide_banner", "-loglevel", "error", "-y", "-i", src, "-vn", "-map", "0:a:0",
            "-c:a", "flac", "-f", "flac", out]


def _stream_sealed(binary: str, data: bytes) -> Iterator[bytes]:
    proc = subprocess.Popen(_transcode_cmd(binary, "pipe:0", "pipe:1"), stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def feed() -> None:
        try:
            proc.stdin.write(data)
        except (BrokenPipeError, OSError):
            pass
        finally:
            try:
                proc.stdin.close()
            except OSError:
                pass

    writer = threading.Thread(target=feed, daemon=True)
    writer.start()
    try:
        while True:
            block = proc.stdout.read(STREAM_CHUNK)
            if not block:
                break
            yield block
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        writer.join(timeout=5)


@router.get("/media/{media_id}/listen")
def media_listen(media_id: int, request: Request):
    row = _audio_row(media_id, request)
    binary = ffmpeg_path()
    if not binary:
        raise HTTPException(409, detail="ffmpeg is needed to play this format")
    if must_not_store(row):
        return StreamingResponse(_stream_sealed(binary, _sealed_bytes(row)), media_type="audio/flac",
                                 headers={"Cache-Control": NO_STORE})
    src = libraryfs.abs_path(row["rel_path"])
    if not os.path.isfile(src):
        raise HTTPException(404, detail="Original file missing on disk")
    out = listen_path(media_id)
    if not os.path.isfile(out):
        tmp = f"{out}.{secrets.token_hex(4)}.part"
        try:
            done = subprocess.run(_transcode_cmd(binary, src, tmp), capture_output=True, timeout=LISTEN_TIMEOUT)
            if done.returncode != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) == 0:
                raise HTTPException(500, detail="ffmpeg could not decode this audio")
            os.replace(tmp, out)
            if not waveform.keep_if_plain(media_id, out):
                raise HTTPException(409, detail="This item was protected while it was prepared")
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(504, detail="Decoding this audio took too long") from exc
        finally:
            if os.path.isfile(tmp):
                os.unlink(tmp)
    return revalidated_file(request, out, "audio/flac")
