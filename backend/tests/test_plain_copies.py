import os

from tests.conftest import HEADERS, pattern, wait_job
from tests.support import sha


def sealed_the_old_way(client, tmp_path):
    from app.services import libraryfs

    src = tmp_path / "outside"
    os.makedirs(src)
    pattern(320, 240).save(src / "pier.jpg", "JPEG", quality=90)
    created = client.post("/api/import", json={"path": str(src), "reference": True}, headers=HEADERS)
    assert wait_job(client, created.json()["job_id"])["phase"] == "done"
    item = client.get("/api/media").json()["items"][0]
    libraryfs.consolidate(item["id"])
    token = client.post("/api/vault/setup", json={"passkey": "pierkey99"}, headers=HEADERS).json()["token"]
    assert client.post(f"/api/media/{item['id']}/hide", headers=HEADERS).status_code == 200
    return src / "pier.jpg", item, {**HEADERS, "x-dam-vault": token}


def test_a_plain_copy_left_by_an_old_seal_is_found_and_moved_only_on_request(client, tmp_path):
    from app import vaultcrypt

    original, item, auth = sealed_the_old_way(client, tmp_path)
    digest = sha(original)
    assert original.exists() and vaultcrypt.is_vaulted(item["id"])
    assert client.get("/api/vault/plain-copies", headers=HEADERS).status_code == 401
    job = client.post("/api/vault/plain-copies/scan", headers=auth).json()["job_id"]
    assert wait_job(client, job)["counts"]["found"] == 1
    listed = client.get("/api/vault/plain-copies", headers=auth).json()["items"]
    assert [(row["media_id"], row["path"]) for row in listed] == [(item["id"], str(original))]
    assert original.exists()
    assert client.post(f"/api/vault/plain-copies/{listed[0]['id']}/move", headers=auth).status_code == 200
    assert not original.exists() and client.get("/api/vault/plain-copies", headers=auth).json()["items"] == []
    assert client.post(f"/api/hidden/{item['id']}/unhide", headers=auth).status_code == 200
    assert sha(original) == digest


def test_ignored_and_changed_copies_are_left_alone(client, tmp_path):
    original, item, auth = sealed_the_old_way(client, tmp_path)
    twin = original.with_name("pier copy.jpg")
    twin.write_bytes(original.read_bytes())
    wait_job(client, client.post("/api/vault/plain-copies/scan", headers=auth).json()["job_id"])
    rows = {row["path"]: row["id"] for row in client.get("/api/vault/plain-copies", headers=auth).json()["items"]}
    assert set(rows) == {str(original), str(twin)}
    assert client.post(f"/api/vault/plain-copies/{rows[str(twin)]}/ignore", headers=auth).status_code == 200
    original.write_bytes(original.read_bytes() + b"edited")
    assert client.post(f"/api/vault/plain-copies/{rows[str(original)]}/move", headers=auth).status_code == 409
    assert original.exists() and twin.exists()
    wait_job(client, client.post("/api/vault/plain-copies/scan", headers=auth).json()["job_id"])
    assert client.get("/api/vault/plain-copies", headers=auth).json()["items"] == []


def test_the_upgrade_scan_runs_once_and_never_moves_anything(client, tmp_path):
    from app.db import setting_get, setting_set
    from app.services import plainscan

    original, item, auth = sealed_the_old_way(client, tmp_path)
    setting_set(plainscan.DONE_KEY, "")
    plainscan.run_once()
    assert setting_get(plainscan.DONE_KEY) and original.exists()
    assert len(client.get("/api/vault/plain-copies", headers=auth).json()["items"]) == 1
