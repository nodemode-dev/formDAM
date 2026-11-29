import hashlib
import os

from tests.conftest import HEADERS, pattern, wait_job
from tests.support import sha


def referenced_library(client, tmp_path):
    src = tmp_path / "outside"
    os.makedirs(src)
    pattern(320, 240).save(src / "harbour.jpg", "JPEG", quality=90)
    created = client.post("/api/import", json={"path": str(src), "reference": True}, headers=HEADERS)
    assert wait_job(client, created.json()["job_id"])["phase"] == "done"
    item = client.get("/api/media").json()["items"][0]
    assert item["referenced"] == 1
    token = client.post("/api/vault/setup", json={"passkey": "harbourkey"}, headers=HEADERS).json()["token"]
    return src / "harbour.jpg", item, {**HEADERS, "x-dam-vault": token}


def test_hiding_a_referenced_original_moves_it_into_the_vault_and_back(client, tmp_path):
    from app import vaultcrypt

    original, item, auth = referenced_library(client, tmp_path)
    digest = sha(original)
    assert client.get("/api/disk/thumb", params={"path": str(original), "s": 128}, headers=HEADERS).status_code == 200
    assert client.post(f"/api/media/{item['id']}/hide", headers=HEADERS).status_code == 200
    assert not original.exists() and vaultcrypt.is_vaulted(item["id"])
    from app.services import fsthumbs

    assert os.listdir(fsthumbs.folder()) == []
    listed = client.get("/api/disk/browse", params={"path": str(original.parent)}, headers=HEADERS).json()
    assert listed["files"] == []
    served = client.get(f"/api/media/{item['id']}/file", headers=auth)
    assert served.status_code == 200 and hashlib.sha256(served.content).hexdigest() == digest
    assert client.post(f"/api/hidden/{item['id']}/unhide", headers=auth).status_code == 200
    assert original.exists() and sha(original) == digest and not vaultcrypt.is_vaulted(item["id"])


def test_a_restored_original_goes_beside_a_file_that_took_its_place(client, tmp_path):
    original, item, auth = referenced_library(client, tmp_path)
    digest = sha(original)
    client.post(f"/api/media/{item['id']}/trash", headers=HEADERS)
    assert not original.exists()
    original.write_bytes(b"someone else's file")
    assert client.post(f"/api/trash/{item['id']}/restore", headers=auth).status_code == 200
    beside = original.with_name("harbour (restored).jpg")
    assert original.read_bytes() == b"someone else's file" and sha(beside) == digest
    row = client.get("/api/media").json()["items"][0]
    assert row["rel_path"] == str(beside) and row["referenced"] == 1


def test_an_unverified_protected_copy_keeps_the_original_and_hides_it_from_the_disk_browser(client, tmp_path, monkeypatch):
    from app import vaultcrypt
    from app.services import vaultrefs

    original, item, auth = referenced_library(client, tmp_path)
    monkeypatch.setattr(vaultrefs, "sealed_matches", lambda sealed, src: False)
    client.post(f"/api/media/{item['id']}/hide", headers=HEADERS)
    assert original.exists() and not vaultcrypt.is_vaulted(item["id"])
    assert os.listdir(os.path.join(os.environ["DAM_LIBRARY"], "vault")) == []
    listed = client.get("/api/disk/browse", params={"path": str(original.parent)}, headers=HEADERS).json()
    assert listed["files"] == []
    for route in ("/api/disk/thumb", "/api/disk/file"):
        assert client.get(route, params={"path": str(original)}, headers=HEADERS).status_code == 404


def test_deleting_a_referenced_original_forever_gives_the_file_back(client, tmp_path):
    original, item, auth = referenced_library(client, tmp_path)
    digest = sha(original)
    client.post(f"/api/media/{item['id']}/trash", headers=HEADERS)
    assert not original.exists()
    assert client.delete(f"/api/trash/{item['id']}", headers=auth).status_code == 200
    assert sha(original) == digest and client.get("/api/media").json()["items"] == []


def test_a_formdam_sidecar_goes_into_the_vault_with_its_original(client, tmp_path):
    original, item, auth = referenced_library(client, tmp_path)
    side = original.with_suffix(".xmp")
    side.write_text('<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="FormDAM"><x exif:GPSLatitude="51,30.0N"/></x:xmpmeta>')
    foreign = tmp_path / "outside" / "notes.xmp"
    foreign.write_text("<x:xmpmeta/>")
    client.post(f"/api/media/{item['id']}/hide", headers=HEADERS)
    assert not side.exists() and foreign.exists()
    assert client.post(f"/api/hidden/{item['id']}/unhide", headers=auth).status_code == 200
    assert "GPSLatitude" in side.read_text()


def test_a_failed_give_back_keeps_the_item_in_recently_deleted(client, tmp_path, monkeypatch):
    from app.services import vaultrefs

    original, item, auth = referenced_library(client, tmp_path)
    client.post(f"/api/media/{item['id']}/trash", headers=HEADERS)

    def blocked(path, taken):
        raise OSError("the drive is not there")

    monkeypatch.setattr(vaultrefs, "restore_path", blocked)
    assert client.delete(f"/api/trash/{item['id']}", headers=auth).status_code == 409
    assert [row["id"] for row in client.get("/api/trash", headers=auth).json()["items"]] == [item["id"]]
