import json
import math
import os
import shutil
import struct
import subprocess
import wave

import numpy as np
import pytest

from tests.conftest import HEADERS, import_dir

FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")
needs_ffmpeg = pytest.mark.skipif(not FFMPEG, reason="ffmpeg is not installed")


def write_wav(path, seconds=1.0, rate=8000, freq=440.0, channels=1, ramp=False):
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        body = bytearray()
        for i in range(frames):
            level = (i / frames) if ramp else 0.6
            sample = int(32767 * level * math.sin(2 * math.pi * freq * i / rate))
            body += struct.pack("<h", sample) * channels
        handle.writeframes(bytes(body))
    return path


def write_mp3(path, seconds=2.0, cover=None, location=None):
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}"]
    if cover:
        cmd += ["-i", str(cover), "-map", "0:a", "-map", "1:v", "-c:v", "mjpeg", "-disposition:v", "attached_pic"]
    cmd += ["-c:a", "libmp3lame", "-b:a", "128k", "-metadata", "title=Harbour Bells", "-metadata", "artist=Tide Choir",
            "-metadata", "album=Shoreline", "-metadata", "genre=Ambient", "-metadata", "track=3/9", "-metadata", "date=2019-05-02"]
    if location:
        cmd += ["-metadata", f"location={location}"]
    cmd += [str(path)]
    subprocess.run(cmd, check=True, capture_output=True)
    return path


def test_audio_extensions_classify_as_audio():
    from app.services import classify
    from app.routers.importer import UPLOAD_EXTS

    for ext in ("mp3", "m4a", "aac", "wav", "aiff", "aif", "flac", "ogg", "oga", "opus", "caf", "wma"):
        kind, mime = classify.media_kind(f"clip.{ext.upper()}")
        assert kind == "audio" and mime.startswith("audio/")
        assert f".{ext}" in UPLOAD_EXTS
    assert classify.media_kind("clip.mov")[0] == "video"
    assert classify.is_timed("audio") and classify.is_timed("video") and not classify.is_timed("image")
    assert classify.audio_only_mime("voice.mp4") == "audio/mp4"


def test_probe_fields_cover_codec_layout_and_tags():
    from app.services import audiometa

    data = {
        "format": {"duration": "12.5", "bit_rate": "320000", "tags": {"TITLE": "Low Tide", "ARTIST": "Pier", "album": "Coast",
                                                                     "genre": "Field", "track": "2", "date": "2021-03-04",
                                                                     "location": "+40.7128-074.0060/"}},
        "streams": [
            {"codec_type": "audio", "codec_name": "flac", "sample_rate": "96000", "channels": 2, "bits_per_raw_sample": "24"},
            {"codec_type": "video", "codec_name": "mjpeg", "disposition": {"attached_pic": 1}},
        ],
    }
    out = audiometa.from_probe(data)
    assert (out["codec"], out["sample_rate"], out["channels"], out["bit_depth"], out["bitrate"]) == ("flac", 96000, 2, 24, 320000)
    assert (out["title"], out["artist"], out["album"], out["genre"], out["track"], out["year"]) == ("Low Tide", "Pier", "Coast", "Field", "2", 2021)
    assert out["has_cover"] is True and out["duration"] == 12.5
    assert out["all"]["Tag artist"] == "Pier"
    assert (out["lat"], out["lon"]) == (40.7128, -74.006)
    apple = audiometa.from_probe({"streams": [{"codec_type": "audio", "tags": {"com.apple.quicktime.location.ISO6709": "-33.8688+151.2093+012.5/"}}]})
    assert (apple["lat"], apple["lon"], apple["alt"]) == (-33.8688, 151.2093, 12.5)
    assert "lat" not in audiometa.from_probe({"format": {"tags": {"location": "+99.0+200.0/"}}, "streams": []})
    pcm = audiometa.from_probe({"streams": [{"codec_type": "audio", "codec_name": "pcm_s16le", "sample_fmt": "s16", "bits_per_sample": 0}]})
    assert pcm["bit_depth"] == 16 and pcm["has_cover"] is False
    lossy = audiometa.from_probe({"streams": [{"codec_type": "audio", "codec_name": "aac", "sample_fmt": "fltp"}]})
    assert lossy["bit_depth"] is None


def test_wave_fallback_reads_layout_without_ffmpeg(tmp_path):
    from app.services import audiometa

    fields = audiometa.wave_fields(str(write_wav(tmp_path / "tone.wav", seconds=0.5, rate=16000, channels=2)))
    assert fields["sample_rate"] == 16000 and fields["channels"] == 2 and fields["bit_depth"] == 16
    assert abs(fields["duration"] - 0.5) < 0.01
    assert audiometa.wave_fields(str(tmp_path / "missing.wav")) == {}


def test_peaks_are_normalised_and_follow_the_signal():
    from app.services import waveform

    ramp = np.linspace(0, 1000, 8000)
    peaks = waveform.peaks_of(ramp, 10)
    assert len(peaks) == 10 and peaks[-1] == 1.0 and peaks[0] < peaks[5] < peaks[-1]
    assert waveform.peaks_of(np.zeros(100), 4) == [0.0, 0.0, 0.0, 0.0]
    assert waveform.pool([0.1, 0.5, 0.2, 0.9], 2) == [0.5, 0.9]
    img = waveform.image(peaks, 384)
    assert img.size == (384, 216)


def test_wav_imports_as_audio_with_metadata_waveform_and_thumb(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    write_wav(src / "tone.wav", seconds=1.5, ramp=True)
    shutil.copy(src / "tone.wav", src / "tone copy.wav")
    counts = import_dir(client, src)
    assert counts["imported"] == 1 and counts["duplicates"] == 1
    item = client.get("/api/media", params={"filter": "audio"}).json()["items"][0]
    assert item["kind"] == "audio" and item["mime"] == "audio/wav"
    assert abs(item["duration"] - 1.5) < 0.05
    assert (item["sample_rate"], item["channels"], item["bit_depth"]) == (8000, 1, 16)
    assert item["face_state"] == 2 and item["clip_state"] == 2 and item["width"] is None

    wave_res = client.get(f"/api/media/{item['id']}/waveform", params={"n": 100})
    assert wave_res.status_code == 200
    peaks = wave_res.json()["peaks"]
    assert len(peaks) == 100 and max(peaks) == 1.0 and peaks[5] < peaks[-5]

    thumb = client.get(f"/api/media/{item['id']}/thumb", params={"s": 384})
    assert thumb.status_code == 200 and thumb.headers["content-type"] == "image/webp"
    from io import BytesIO
    from PIL import Image

    assert Image.open(BytesIO(thumb.content)).size == (384, 216)
    played = client.get(f"/api/media/{item['id']}/file")
    assert played.status_code == 200 and played.headers["content-type"] == "audio/wav"


def test_audio_lists_counts_filters_and_sorts(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    write_wav(src / "short.wav", seconds=0.4)
    write_wav(src / "long.wav", seconds=1.2, freq=220.0)
    import_dir(client, src)
    summary = client.get("/api/summary").json()
    assert summary["audio"] == 2 and summary["videos"] == 0 and summary["photos"] == 0
    types = {t["key"]: t["count"] for t in client.get("/api/media-types").json()["types"]}
    assert types["audio"] == 2

    def browse(spec):
        return [m["name"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]]

    assert browse({"rules": [{"field": "flag", "value": "audio"}], "sort": "duration"}) == ["long.wav", "short.wav"]
    assert browse({"rules": [{"field": "kind", "value": "audio"}], "sort": "duration_short"}) == ["short.wav", "long.wav"]
    assert browse({"rules": [{"field": "flag", "value": "photo"}]}) == []
    assert browse({"rules": [{"field": "flag", "value": "lossless"}, {"field": "sample_rate", "op": ">=", "value": 8000}]}) != []
    first = client.get("/api/browse", params={"spec": json.dumps({"rules": [{"field": "flag", "value": "audio"}], "sort": "duration"}), "limit": 1}).json()
    rest = client.get("/api/browse", params={"spec": json.dumps({"rules": [{"field": "flag", "value": "audio"}], "sort": "duration"}),
                                             "cursor": json.dumps(first["next"]), "limit": 1}).json()
    assert [m["name"] for m in first["items"] + rest["items"]] == ["long.wav", "short.wav"]


def test_upload_imports_audio(client, tmp_path):
    path = write_wav(tmp_path / "dropped.wav", seconds=0.3)
    with open(path, "rb") as handle:
        res = client.post("/api/import/upload", files=[("files", ("dropped.wav", handle, "audio/wav"))], headers=HEADERS)
    assert res.status_code == 200 and res.json()["counts"]["imported"] == 1
    media_id = res.json()["ids"][0]
    assert client.get(f"/api/media/{media_id}").json()["kind"] == "audio"


def test_waveform_refuses_non_audio(client, tmp_path):
    from tests.conftest import pattern

    src = tmp_path / "src"
    os.makedirs(src)
    pattern(64, 48).save(src / "still.jpg", "JPEG")
    import_dir(client, src)
    media_id = client.get("/api/media").json()["items"][0]["id"]
    assert client.get(f"/api/media/{media_id}/waveform").status_code == 415
    assert client.get(f"/api/media/{media_id}/listen").status_code == 415


@needs_ffmpeg
def test_mp3_tags_cover_art_and_search(client, tmp_path):
    from tests.conftest import pattern

    src = tmp_path / "src"
    os.makedirs(src)
    art = tmp_path / "art.jpg"
    pattern(300, 300).save(art, "JPEG")
    write_mp3(src / "bells.mp3", cover=art)
    import_dir(client, src)
    item = client.get("/api/media", params={"filter": "audio"}).json()["items"][0]
    assert item["kind"] == "audio" and item["mime"] == "audio/mpeg" and item["audio_codec"] == "mp3"
    assert (item["title"], item["artist"], item["album_title"], item["genre"], item["track"], item["release_year"]) == (
        "Harbour Bells", "Tide Choir", "Shoreline", "Ambient", "3/9", 2019)
    assert item["has_cover"] == 1 and item["width"] is None and abs(item["duration"] - 2.0) < 0.2
    thumb = client.get(f"/api/media/{item['id']}/thumb", params={"s": 384})
    from io import BytesIO
    from PIL import Image

    assert Image.open(BytesIO(thumb.content)).size == (384, 384)
    hits = client.get("/api/media/search", params={"q": "Tide Choir"}).json()["items"]
    assert [h["id"] for h in hits] == [item["id"]]
    spec = {"text": "shoreline"}
    assert [m["id"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]] == [item["id"]]
    spec = {"rules": [{"field": "artist", "op": "contains", "value": "choir"}, {"field": "flag", "value": "cover_art"}]}
    assert [m["id"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]] == [item["id"]]
    details = client.get(f"/api/media/{item['id']}/details").json()
    assert details["exif"]["Tag artist"] == "Tide Choir"


@needs_ffmpeg
def test_listen_transcodes_for_the_browser(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=1",
                    "-c:a", "pcm_s16be", str(src / "bell.aiff")], check=True, capture_output=True)
    import_dir(client, src)
    item = client.get("/api/media", params={"filter": "audio"}).json()["items"][0]
    assert item["mime"] == "audio/aiff" and item["bit_depth"] == 16
    res = client.get(f"/api/media/{item['id']}/listen")
    assert res.status_code == 200 and res.headers["content-type"] == "audio/flac" and res.content[:4] == b"fLaC"


@needs_ffmpeg
def test_sound_only_mp4_is_audio(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=1",
                    "-c:a", "aac", str(src / "memo.mp4")], check=True, capture_output=True)
    import_dir(client, src)
    item = client.get("/api/media").json()["items"][0]
    assert item["kind"] == "audio" and item["mime"] == "audio/mp4"
