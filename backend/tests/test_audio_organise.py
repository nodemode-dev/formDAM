import json
import os
import subprocess
import time

import pytest

from tests.conftest import HEADERS, import_dir, wait_job
from tests.test_audio_import import needs_ffmpeg, write_mp3, write_wav


def one_audio(client, tmp_path, seconds=2.0):
    src = tmp_path / "src"
    os.makedirs(src, exist_ok=True)
    write_wav(src / "take.wav", seconds=seconds, rate=16000, ramp=True)
    import_dir(client, src)
    return client.get("/api/media", params={"filter": "audio"}).json()["items"][0]


def test_rating_label_keywords_and_albums_apply_to_audio(client, tmp_path):
    item = one_audio(client, tmp_path)
    media_id = item["id"]
    assert client.patch(f"/api/media/{media_id}/meta", json={"rating": 4, "label": "green", "title": "Harbour take"}, headers=HEADERS).status_code == 200
    assert client.post("/api/media/keywords", json={"ids": [media_id], "add": ["fieldwork"], "remove": []}, headers=HEADERS).status_code == 200
    album = client.post("/api/albums", json={"name": "Sounds"}, headers=HEADERS).json()["id"]
    assert client.post(f"/api/albums/{album}/items", json={"media_ids": [media_id]}, headers=HEADERS).json()["added"] == 1
    details = client.get(f"/api/media/{media_id}/details").json()
    assert (details["rating"], details["label"], details["title"]) == (4, "green", "Harbour take")
    assert [k["name"] for k in details["keywords"]] == ["fieldwork"]
    assert [a["name"] for a in details["albums"]] == ["Sounds"]
    spec = {"rules": [{"field": "flag", "value": "audio"}, {"field": "rating", "op": ">=", "value": 4}, {"field": "keyword", "value": "fieldwork"}]}
    assert [m["id"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]] == [media_id]


def test_sidecar_round_trip_for_audio(client, tmp_path):
    from app.services import libraryfs, xmpsvc

    item = one_audio(client, tmp_path)
    media_id = item["id"]
    client.patch(f"/api/media/{media_id}/meta", json={"rating": 3, "caption": "Gulls at dawn"}, headers=HEADERS)
    job = client.post("/api/xmp/write", json={"ids": [media_id]}, headers=HEADERS).json()["job_id"]
    assert wait_job(client, job)["phase"] == "done"
    side = xmpsvc.sidecar_for(libraryfs.abs_path(item["rel_path"]))
    assert side.endswith("take.xmp") and os.path.isfile(side)
    client.patch(f"/api/media/{media_id}/meta", json={"rating": 0, "caption": ""}, headers=HEADERS)
    assert client.post("/api/xmp/read", json={"ids": [media_id]}, headers=HEADERS).json() == {"read": 1}
    details = client.get(f"/api/media/{media_id}/details").json()
    assert (details["rating"], details["caption"]) == (3, "Gulls at dawn")


def test_trash_and_restore_audio(client, tmp_path):
    item = one_audio(client, tmp_path)
    media_id = item["id"]
    assert client.post(f"/api/media/{media_id}/trash", headers=HEADERS).status_code == 200
    assert client.get("/api/summary").json()["audio"] == 0
    token = client.post("/api/vault/setup", json={"passkey": "trashkey"}, headers=HEADERS).json()["token"]
    auth = {**HEADERS, "x-dam-vault": token}
    assert client.post(f"/api/trash/{media_id}/restore", headers=auth).status_code == 200
    assert client.get("/api/summary").json()["audio"] == 1


def test_hidden_audio_is_sealed_and_still_plays(client, tmp_path):
    from app.services import libraryfs, waveform

    item = one_audio(client, tmp_path)
    media_id = item["id"]
    original = libraryfs.abs_path(item["rel_path"])
    with open(original, "rb") as handle:
        plain = handle.read()
    token = client.post("/api/vault/setup", json={"passkey": "vaultkey9"}, headers=HEADERS).json()["token"]
    auth = {**HEADERS, "x-dam-vault": token}
    assert client.post(f"/api/media/{media_id}/hide", headers=HEADERS).status_code == 200
    deadline = time.monotonic() + 10
    while os.path.exists(original) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not os.path.exists(original)
    assert not os.path.exists(waveform.cache_path(media_id))
    assert client.get(f"/api/media/{media_id}/waveform").status_code == 401
    res = client.get(f"/api/media/{media_id}/waveform", params={"n": 60}, headers=auth)
    assert res.status_code == 200 and res.headers["cache-control"] == "no-store" and len(res.json()["peaks"]) == 60
    assert not os.path.exists(waveform.cache_path(media_id))
    played = client.get(f"/api/media/{media_id}/file", headers=auth)
    assert played.status_code == 200 and played.content == plain
    thumb = client.get(f"/api/media/{media_id}/thumb", headers=auth)
    assert thumb.status_code == 200 and thumb.headers["cache-control"] == "no-store"


def test_trim_needs_a_timed_item_and_an_order(client, tmp_path):
    item = one_audio(client, tmp_path)
    media_id = item["id"]
    assert client.post(f"/api/media/{media_id}/trim", json={"trim_in": 1.0, "trim_out": 0.5}, headers=HEADERS).status_code == 400
    assert client.post(f"/api/media/{media_id}/trim/export", headers=HEADERS).status_code == 400
    saved = client.post(f"/api/media/{media_id}/trim", json={"trim_in": 0.5, "trim_out": 1.5}, headers=HEADERS)
    assert saved.status_code == 200 and client.get(f"/api/media/{media_id}").json()["trim_out"] == 1.5


def test_trim_command_and_codec_choice():
    from app.services import trimsvc

    copy = trimsvc.command("ff", "in.wav", "out.wav", 0.5, 1.5)
    assert copy[copy.index("-ss") + 1] == "0.500" and copy[copy.index("-t") + 1] == "1.000" and "copy" in copy
    loud = trimsvc.command("ff", "in.wav", "out.wav", 0.0, None, True, "pcm_s16le", 44100)
    assert "-ss" not in loud and "-t" not in loud and trimsvc.LOUDNORM in loud and loud[loud.index("-ar") + 1] == "44100"
    assert trimsvc.output_codec(".wav", 24, frozenset()) == (".wav", "pcm_s24le")
    assert trimsvc.output_codec(".mp3", None, frozenset({"libmp3lame"})) == (".mp3", "libmp3lame")
    assert trimsvc.output_codec(".mp3", None, frozenset()) == trimsvc.FALLBACK
    assert trimsvc.target_name("take", ".wav", True) == "take_trim_loud.wav"


@needs_ffmpeg
@pytest.mark.parametrize("normalise", [False, True])
def test_trim_export_makes_a_new_audio_item(client, tmp_path, normalise):
    item = one_audio(client, tmp_path, seconds=3.0)
    media_id = item["id"]
    client.post(f"/api/media/{media_id}/trim", json={"trim_in": 0.5, "trim_out": 2.0}, headers=HEADERS)
    res = client.post(f"/api/media/{media_id}/trim/export", params={"normalise": normalise}, headers=HEADERS)
    assert res.status_code == 200, res.text
    clip = client.get(f"/api/media/{res.json()['id']}").json()
    assert clip["kind"] == "audio" and abs(clip["duration"] - 1.5) < 0.1
    assert clip["name"] == ("take_trim_loud.wav" if normalise else "take_trim.wav")
    assert clip["sample_rate"] == 16000
    assert client.get("/api/summary").json()["audio"] == 2


@needs_ffmpeg
def test_normalise_is_only_for_audio(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=2:size=64x48:rate=10",
                    "-pix_fmt", "yuv420p", str(src / "clip.mp4")], check=True, capture_output=True)
    import_dir(client, src)
    media_id = client.get("/api/media", params={"filter": "videos"}).json()["items"][0]["id"]
    client.post(f"/api/media/{media_id}/trim", json={"trim_in": 0.5, "trim_out": 1.5}, headers=HEADERS)
    assert client.post(f"/api/media/{media_id}/trim/export", params={"normalise": True}, headers=HEADERS).status_code == 400


@needs_ffmpeg
def test_export_strips_audio_whenever_location_is_left_out(client, tmp_path):
    from app.services import audiometa

    src = tmp_path / "src"
    os.makedirs(src)
    write_mp3(src / "bells.mp3", location="+51.5074-000.1278/")
    import_dir(client, src)
    item = client.get("/api/media", params={"filter": "audio"}).json()["items"][0]
    assert (round(item["lat"], 4), round(item["lon"], 4)) == (51.5074, -0.1278)
    from app.db import ex

    ex("UPDATE media SET lat=NULL, lon=NULL WHERE id=?", (item["id"],))
    cases = (("kept", {}, "Tide Choir", True), ("no-place", {"location": False}, "", False),
             ("bare", {"metadata": "none", "original": True}, "", False))
    for folder, options, artist, located in cases:
        dest = tmp_path / folder
        job = client.post("/api/export", json={"ids": [item["id"]], "dest": str(dest), "options": options}, headers=HEADERS).json()["job_id"]
        assert wait_job(client, job)["phase"] == "done"
        files = [n for n in os.listdir(dest) if n.endswith(".mp3")]
        assert len(files) == 1
        found = audiometa.read_audio(str(dest / files[0]))
        assert found.get("artist", "") == artist
        assert ("lat" in found) is located


@needs_ffmpeg
def test_share_package_strips_audio_without_location(tmp_path):
    from app.services import audiometa, packagesvc

    path = tmp_path / "bells.mp3"
    write_mp3(path, location="+51.5074-000.1278/")
    row = {"kind": "audio", "rel_path": str(path), "name": "bells.mp3", "location_hidden": 0, "lat": None}
    out = packagesvc._payload(row, False, str(tmp_path))
    assert out["path"] != str(path)
    assert "lat" not in audiometa.read_audio(out["path"])


@needs_ffmpeg
def test_listen_copy_is_purged_and_never_written_for_sealed_items(client, tmp_path):
    from app.routers.audio import listen_path

    item = one_audio(client, tmp_path)
    media_id = item["id"]
    assert client.get(f"/api/media/{media_id}/listen").status_code == 200
    assert os.path.isfile(listen_path(media_id))
    token = client.post("/api/vault/setup", json={"passkey": "vaultkey9"}, headers=HEADERS).json()["token"]
    auth = {**HEADERS, "x-dam-vault": token}
    assert client.post(f"/api/media/{media_id}/hide", headers=HEADERS).status_code == 200
    assert not os.path.exists(listen_path(media_id))
    res = client.get(f"/api/media/{media_id}/listen", headers=auth)
    assert res.status_code == 200 and res.content[:4] == b"fLaC" and res.headers["cache-control"] == "no-store"
    assert not os.path.exists(listen_path(media_id))


@needs_ffmpeg
def test_listen_copy_goes_with_trash_even_without_a_vault(client, tmp_path):
    from app.routers.audio import listen_path
    from app.services import waveform

    item = one_audio(client, tmp_path)
    media_id = item["id"]
    client.get(f"/api/media/{media_id}/listen")
    assert os.path.isfile(listen_path(media_id)) and os.path.isfile(waveform.cache_path(media_id))
    assert client.post(f"/api/media/{media_id}/trash", headers=HEADERS).status_code == 200
    assert not os.path.exists(listen_path(media_id))
    assert not os.path.exists(waveform.cache_path(media_id))


def test_a_sealed_wav_shows_its_waveform_without_ffmpeg(client, tmp_path, monkeypatch):
    from app.services import waveform

    item = one_audio(client, tmp_path)
    token = client.post("/api/vault/setup", json={"passkey": "vaultkey9"}, headers=HEADERS).json()["token"]
    client.post(f"/api/media/{item['id']}/hide", headers=HEADERS)
    monkeypatch.setattr(waveform, "ffmpeg_path", lambda: None)
    res = client.get(f"/api/media/{item['id']}/waveform", params={"n": 60}, headers={**HEADERS, "x-dam-vault": token})
    assert res.status_code == 200 and len(res.json()["peaks"]) == 60
