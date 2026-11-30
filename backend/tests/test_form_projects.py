import base64
import io
import json
import os
import time
import zipfile

from PIL import Image

from tests.conftest import HEADERS, import_dir


def png_bytes(color, size=(64, 40)):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "PNG")
    return out.getvalue()


def zip_project(path, manifest=None, preview=None):
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("document.json", json.dumps({"shapes": []}))
        if manifest is not None:
            archive.writestr("manifest.json", json.dumps(manifest))
        if preview is not None:
            archive.writestr("preview.png", preview)
    return path


def settle(client):
    from app.services import assetwork

    assetwork.drain()


def item_named(client, name):
    items = client.get("/api/media", params={"filter": "projects"}).json()["items"]
    return next(i for i in items if i["name"] == name)


def test_registry_maps_family_extensions(tmp_path, monkeypatch):
    from app.services import classify, formapps

    monkeypatch.setenv("FORMPORTAL_ROOT", str(tmp_path / "portal"))
    exts = formapps.extension_map()
    for ext, app in ((".fcad", "formcad"), (".fdoc", "formdesign"), (".fmw", "formwav"), (".formpkg", "formext"), (".fc", "formcut")):
        assert exts[ext] == app
    assert classify.media_kind("plan.FCAD") == ("project", classify.PROJECT_MIME)
    os.makedirs(tmp_path / "portal" / "catalog")
    (tmp_path / "portal" / "catalog" / "apps.json").write_text(json.dumps(
        {"products": [{"id": "formnew", "name": "FormNew", "identifier": "dev.example.formnew", "project_extensions": [".fnew"]},
                      {"id": "formcad", "name": "FormCAD", "project_extensions": [".fcadx"]}]}))
    exts = formapps.extension_map()
    assert exts[".fnew"] == "formnew" and exts[".fcadx"] == "formcad" and exts[".fcad"] == "formcad"


def test_project_with_preview_and_manifest(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    manifest = {"app": "formcad", "format_version": 3, "title": "Bracket", "pages": 4,
                "created": "2026-01-02T03:04:05Z", "modified": "2026-02-03T04:05:06Z"}
    zip_project(src / "bracket.fcad", manifest, png_bytes((10, 200, 30)))
    import_dir(client, src)
    settle(client)
    item = item_named(client, "bracket.fcad")
    assert (item["kind"], item["app_id"], item["subkind"]) == ("project", "formcad", "formcad")
    assert item["preview_state"] == 1 and item["pages"] == 4 and item["title"] == "Bracket"
    assert item["asset"]["preview"] == "embedded" and item["asset"]["format_version"] == 3
    assert item["asset"]["app_name"] == "FormCAD" and item["asset"]["counts"] == {"pages": 4}
    assert abs(item["created_ts"] - 1767323045.0) < 1
    thumb = client.get(f"/api/media/{item['id']}/thumb", params={"s": 192})
    assert thumb.status_code == 200
    with Image.open(io.BytesIO(thumb.content)) as img:
        r, g, b = img.convert("RGB").getpixel((img.width // 2, img.height // 2))
    assert g > 150 and r < 60


def test_project_without_convention_uses_the_app_icon(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    (src / "mix.fmw").write_bytes(b"\x00binary session")
    import_dir(client, src)
    settle(client)
    item = item_named(client, "mix.fmw")
    assert item["asset"]["preview"] == "app_icon" and item["asset"]["has_manifest"] is False
    assert item["asset"]["app_name"] == "FormWav" and item["preview_state"] == 1
    assert client.get(f"/api/media/{item['id']}/thumb").status_code == 200


def test_json_project_carries_its_manifest_and_preview(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    url = "data:image/png;base64," + base64.b64encode(png_bytes((200, 10, 10))).decode()
    (src / "deck.fdec").write_text(json.dumps({"manifest": {"title": "Pitch", "count": {"slides": 12}}, "preview": url}))
    import_dir(client, src)
    settle(client)
    item = item_named(client, "deck.fdec")
    assert item["asset"]["preview"] == "embedded" and item["pages"] == 12 and item["title"] == "Pitch"


def test_projects_filter_count_search_and_smart_rules(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    zip_project(src / "a.fcad", {"pages": 2})
    zip_project(src / "b.fdoc", {"pages": 9})
    Image.new("RGB", (20, 20)).save(src / "photo.png")
    import_dir(client, src)
    settle(client)
    assert client.get("/api/summary").json()["projects"] == 2
    assert {i["name"] for i in client.get("/api/media", params={"filter": "projects"}).json()["items"]} == {"a.fcad", "b.fdoc"}
    spec = {"rules": [{"field": "flag", "value": "project"}, {"field": "app", "op": "contains", "value": "formdesign"}]}
    assert [m["name"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]] == ["b.fdoc"]
    spec = {"rules": [{"field": "pages", "op": ">=", "value": 5}]}
    assert [m["name"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]] == ["b.fdoc"]


def test_organise_trash_and_hide_projects(client, tmp_path):
    from app.services import assetstore

    src = tmp_path / "src"
    os.makedirs(src)
    zip_project(src / "plan.fcad", {"pages": 1}, png_bytes((0, 0, 255)))
    import_dir(client, src)
    settle(client)
    media_id = item_named(client, "plan.fcad")["id"]
    assert client.patch(f"/api/media/{media_id}/meta", json={"rating": 5, "label": "red"}, headers=HEADERS).status_code == 200
    assert client.post("/api/media/keywords", json={"ids": [media_id], "add": ["bracket"], "remove": []}, headers=HEADERS).status_code == 200
    album = client.post("/api/albums", json={"name": "Parts"}, headers=HEADERS).json()["id"]
    assert client.post(f"/api/albums/{album}/items", json={"media_ids": [media_id]}, headers=HEADERS).json()["added"] == 1
    details = client.get(f"/api/media/{media_id}/details").json()
    assert (details["rating"], details["label"], [k["name"] for k in details["keywords"]]) == (5, "red", ["bracket"])
    assert os.path.isfile(assetstore.preview_path(media_id))
    assert client.post(f"/api/media/{media_id}/hide", headers=HEADERS).status_code == 200
    assert not os.path.exists(assetstore.preview_path(media_id))
    assert client.get("/api/summary").json()["projects"] == 0


def test_hidden_project_is_sealed_in_the_vault(client, tmp_path):
    from app.services import assetstore, libraryfs

    src = tmp_path / "src"
    os.makedirs(src)
    zip_project(src / "secret.fcad", {"pages": 1}, png_bytes((255, 255, 0)))
    import_dir(client, src)
    settle(client)
    item = item_named(client, "secret.fcad")
    original = libraryfs.abs_path(item["rel_path"])
    token = client.post("/api/vault/setup", json={"passkey": "vaultkey9"}, headers=HEADERS).json()["token"]
    auth = {**HEADERS, "x-dam-vault": token}
    assert client.post(f"/api/media/{item['id']}/hide", headers=HEADERS).status_code == 200
    deadline = time.monotonic() + 10
    while os.path.exists(original) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not os.path.exists(original) and not os.path.exists(assetstore.preview_path(item["id"]))
    res = client.get(f"/api/media/{item['id']}/thumb", headers=auth)
    assert res.status_code == 200 and res.headers["cache-control"] == "no-store"
    assert client.post(f"/api/media/{item['id']}/open-in-app", headers=auth).status_code == 409


def test_open_in_app_goes_through_formportal_when_present(client, tmp_path, monkeypatch):
    from app.services import formapps

    src = tmp_path / "src"
    os.makedirs(src)
    zip_project(src / "part.fcad", {})
    import_dir(client, src)
    media_id = item_named(client, "part.fcad")["id"]
    portal = tmp_path / "formportal"
    portal.write_text("")
    monkeypatch.setenv("FORMPORTAL_BIN", str(portal))
    calls = []
    monkeypatch.setattr(formapps.subprocess, "Popen", lambda cmd, **_: calls.append(cmd))
    res = client.post(f"/api/media/{media_id}/open-in-app", headers=HEADERS)
    assert res.status_code == 200 and res.json()["via"] == "formportal" and res.json()["app"] == "FormCAD"
    assert calls[0][:2] == [str(portal), "open-file"] and calls[0][2].endswith("part.fcad")
    monkeypatch.setenv("FORMPORTAL_BIN", str(tmp_path / "missing"))
    via, cmd = formapps.open_plan("/x/part.fdoc", formapps.registry()["formdesign"])
    assert via in ("app", "system") and cmd[-1] == "/x/part.fdoc"


def test_slow_preview_never_blocks_import(client, tmp_path, monkeypatch):
    from app.services import assetkinds

    def slow(path, row):
        time.sleep(3)
        return assetkinds.Extract()

    monkeypatch.setattr(assetkinds, "handler_for", lambda kind, subkind: slow)
    src = tmp_path / "src"
    os.makedirs(src)
    for n in range(3):
        zip_project(src / f"p{n}.fcad", {"pages": n})
    started = time.monotonic()
    counts = import_dir(client, src)
    assert counts["imported"] == 3 and time.monotonic() - started < 2.5


def test_export_and_share_projects_as_originals(client, tmp_path):
    from app.services import gallerysvc
    from tests.conftest import wait_job

    src = tmp_path / "src"
    os.makedirs(src)
    zip_project(src / "kit.fcad", {"pages": 1})
    import_dir(client, src)
    media_id = item_named(client, "kit.fcad")["id"]
    dest = tmp_path / "out"
    job = client.post("/api/export", json={"ids": [media_id], "dest": str(dest), "options": {"location": False}}, headers=HEADERS).json()["job_id"]
    assert wait_job(client, job)["phase"] == "done"
    assert zipfile.is_zipfile(dest / "kit.fcad")
    shared = gallerysvc.download_path({"include_location": 0}, media_id)
    assert shared.endswith(".fcad") and zipfile.is_zipfile(shared)
    assert gallerysvc.download_path({"include_location": 1}, media_id).endswith("kit.fcad")


def test_media_kinds_count_as_previewed(client, tmp_path):
    from tests.test_audio_import import write_wav

    src = tmp_path / "src"
    os.makedirs(src)
    Image.new("RGB", (20, 20), (9, 9, 9)).save(src / "photo.png")
    write_wav(src / "take.wav")
    zip_project(src / "plan.fcad", {"pages": 1})
    import_dir(client, src)
    states = {i["name"]: i["preview_state"] for i in client.get("/api/media").json()["items"]}
    assert states["photo.png"] == 1 and states["take.wav"] == 1
    settle(client)
    spec = {"rules": [{"field": "flag", "value": "has_preview"}]}
    names = {m["name"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]}
    assert names == {"photo.png", "take.wav", "plan.fcad"}
