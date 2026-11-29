import os

from tests.conftest import HEADERS, import_dir, pattern


def test_trash_lock_restore_and_delete(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    pattern(320, 240).save(src / "one.jpg", "JPEG")
    pattern(240, 320, "v").save(src / "two.jpg", "JPEG")
    import_dir(client, src)
    a, b = [m["id"] for m in client.get("/api/media").json()["items"]]

    assert client.post(f"/api/media/{a}/trash", headers=HEADERS).status_code == 200
    assert a not in [m["id"] for m in client.get("/api/media").json()["items"]]

    assert client.get("/api/trash").status_code == 401
    token = client.post("/api/vault/setup", json={"passkey": "trashkey"}, headers=HEADERS).json()["token"]
    auth = {**HEADERS, "x-dam-vault": token}
    trash = client.get("/api/trash", headers=auth).json()
    assert [m["id"] for m in trash["items"]] == [a]
    assert trash["items"][0]["days_left"] <= trash["retention_days"]

    assert client.post(f"/api/trash/{a}/restore", headers=auth).status_code == 200
    assert a in [m["id"] for m in client.get("/api/media").json()["items"]]

    client.post(f"/api/media/{b}/trash", headers=HEADERS)
    rel = client.get(f"/api/media/{b}", headers=auth).json()["rel_path"]
    from app.services.libraryfs import abs_path
    on_disk = abs_path(rel)
    assert client.delete(f"/api/trash/{b}", headers=auth).status_code == 200
    assert not os.path.exists(on_disk)
    assert client.get(f"/api/media/{b}", headers=auth).status_code == 404


def test_deleting_an_item_keeps_an_edit_file_another_item_uses(client, tmp_path):
    import json

    from app.db import ex
    from app.services.extedit import edits_dir

    src = tmp_path / "src"
    os.makedirs(src)
    pattern(320, 240).save(src / "one.jpg", "JPEG")
    pattern(240, 320, "v").save(src / "two.jpg", "JPEG")
    import_dir(client, src)
    a, b = [m["id"] for m in client.get("/api/media").json()["items"]]
    os.makedirs(edits_dir(), exist_ok=True)
    shared = os.path.join(edits_dir(), f"{a}-1732000000-1.jpg")
    own = os.path.join(edits_dir(), f"{a}-1732000001.jpg")
    pattern(64, 48).save(shared, "JPEG")
    pattern(64, 48).save(own, "JPEG")
    ex("UPDATE media SET edit_json=? WHERE id=?", (json.dumps({"external": {"file": os.path.basename(shared)}}), b))

    client.post(f"/api/media/{a}/trash", headers=HEADERS)
    token = client.post("/api/vault/setup", json={"passkey": "trashkey"}, headers=HEADERS).json()["token"]
    assert client.delete(f"/api/trash/{a}", headers={**HEADERS, "x-dam-vault": token}).status_code == 200
    assert os.path.isfile(shared)
    assert not os.path.exists(own)
