import os
import subprocess

from PIL import Image

from tests.conftest import HEADERS
from tests.test_audio_import import needs_ffmpeg
from tests.test_audio_organise import one_audio

GPS_TAG = 0x8825


def located_jpeg(path):
    img = Image.new("RGB", (32, 32), (200, 40, 40))
    exif = Image.Exif()
    exif.get_ifd(GPS_TAG).update({1: "N", 2: (51.0, 30.0, 0.0), 3: "W", 4: (0.0, 7.0, 0.0)})
    img.save(path, "JPEG", exif=exif)
    return path


def mp3_with_located_cover(tmp_path):
    cover = located_jpeg(tmp_path / "cover.jpg")
    path = tmp_path / "bells.mp3"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=1",
                    "-i", str(cover), "-map", "0:a", "-map", "1:v", "-c:a", "libmp3lame", "-c:v", "copy",
                    "-disposition:v", "attached_pic", str(path)], check=True, capture_output=True)
    return path


def cover_bytes(path, out):
    done = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(path), "-map", "0:v:0",
                           "-c", "copy", "-f", "image2", str(out)], capture_output=True)
    return out.read_bytes() if done.returncode == 0 and out.exists() else None


@needs_ffmpeg
def test_package_strip_leaves_no_location_in_the_cover(tmp_path):
    from app.services import packagesvc

    path = mp3_with_located_cover(tmp_path)
    assert b"Exif" in cover_bytes(path, tmp_path / "before.jpg")
    row = {"kind": "audio", "rel_path": str(path), "name": "bells.mp3", "location_hidden": 0, "lat": None}
    out = packagesvc._payload(row, False, str(tmp_path))
    after = cover_bytes(out["path"], tmp_path / "after.bin")
    assert after is not None and after[:4] == b"\x89PNG" and b"Exif" not in after


@needs_ffmpeg
def test_share_download_leaves_no_location_in_the_cover(client, tmp_path):
    from app.db import ex
    from app.services import gallerysvc

    src = tmp_path / "src"
    os.makedirs(src)
    os.replace(mp3_with_located_cover(tmp_path), src / "bells.mp3")
    from tests.conftest import import_dir

    import_dir(client, src)
    media_id = client.get("/api/media", params={"filter": "audio"}).json()["items"][0]["id"]
    ex("UPDATE media SET trim_in=0.1, trim_out=0.8 WHERE id=?", (media_id,))
    out = gallerysvc.download_path({"include_location": 0}, media_id)
    assert out and os.path.isfile(out)
    after = cover_bytes(out, tmp_path / "after.bin")
    assert after is not None and after[:4] == b"\x89PNG" and b"Exif" not in after


def test_waveform_written_while_item_is_hidden_is_dropped(client, tmp_path, monkeypatch):
    from app.db import ex
    from app.services import libraryfs, waveform

    item = one_audio(client, tmp_path)
    media_id = item["id"]
    cache = waveform.cache_path(media_id)
    if os.path.exists(cache):
        os.unlink(cache)

    def hide_then_decode(**_):
        ex("UPDATE media SET hidden=1 WHERE id=?", (media_id,))
        return [0.5, 1.0, 0.25]

    monkeypatch.setattr(waveform, "decode", hide_then_decode)
    assert waveform.cached(media_id, libraryfs.abs_path(item["rel_path"]), 2.0) == [0.5, 1.0, 0.25]
    assert not os.path.exists(cache)


@needs_ffmpeg
def test_listen_copy_written_while_item_is_hidden_is_dropped(client, tmp_path, monkeypatch):
    from app.db import ex
    from app.routers import audio

    item = one_audio(client, tmp_path)
    media_id = item["id"]
    real_run = subprocess.run

    def run_then_hide(*args, **kwargs):
        done = real_run(*args, **kwargs)
        ex("UPDATE media SET hidden=1 WHERE id=?", (media_id,))
        return done

    monkeypatch.setattr(audio.subprocess, "run", run_then_hide)
    res = client.get(f"/api/media/{media_id}/listen", headers=HEADERS)
    assert res.status_code == 409
    assert not os.path.exists(audio.listen_path(media_id))
