import os

import pytest

from tests.conftest import HEADERS, import_dir, pattern, wait_job

IPTC = {
    "headline": "Head line", "creator": "A. Maker", "creatorJob": "Photographer", "creatorAddress": "1 Test St",
    "creatorCity": "Testville", "creatorState": "TS", "creatorCountry": "Testland", "creatorEmail": "a@example.test",
    "creatorPhone": "+1 555 0100", "creatorUrl": "https://example.test", "copyright": "(c) 2026 A. Maker",
    "copyrightStatus": "Copyrighted", "rightsUsage": "Editorial use", "copyrightUrl": "https://example.test/rights",
    "sublocation": "Old Town", "city": "Testville", "state": "TS", "country": "Testland", "isoCountryCode": "TL",
    "jobId": "JOB-7", "instructions": "Embargo none", "credit": "Credit Line", "source": "Source Line",
    "intellectualGenre": "Feature", "scene": "010000, 020000", "subjectCode": "01001000", "event": "Test Event",
    "personShown": "Ann, Bob", "extendedDescription": "Long accessible text",
    "title": "A title", "caption": "A caption", "altText": "Alt words",
}


def record():
    return {"rating": 4, "label": "red", "favorite": True, "captureTime": "2026-03-04T05:06:07",
            "keywords": ["Places|Paris", "Pets"], "meta": dict(IPTC)}


def test_the_field_table_in_the_test_covers_every_engine_field():
    from app.services import xmpsvc

    assert set(xmpsvc.FIELDS) | {"title", "caption", "altText"} == set(IPTC)


def test_build_then_parse_keeps_every_field():
    from app.services import xmpsvc

    parsed = xmpsvc.parse_xmp(xmpsvc.build_xmp(record()))
    assert parsed["meta"] == IPTC
    assert parsed["rating"] == 4 and parsed["label"] == "Red" and parsed["favorite"] is True
    assert sorted(parsed["keywords"]) == ["Pets", "Places|Paris"]


@pytest.mark.parametrize("text", ["A & B <tag> \"quoted\" 'single'", "Zoe's café – 日本"])
def test_special_characters_survive_the_round_trip(text):
    from app.services import xmpsvc

    rec = {"rating": 0, "meta": {"headline": text, "caption": text, "creator": text}}
    meta = xmpsvc.parse_xmp(xmpsvc.build_xmp(rec))["meta"]
    assert meta == {"headline": text, "caption": text, "creator": text}


def test_rejected_rating_round_trips_as_minus_one():
    from app.services import xmpsvc

    assert xmpsvc.parse_xmp(xmpsvc.build_xmp({"rating": -1}))["rating"] == -1


@pytest.fixture
def one_photo(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    pattern(400, 300).save(src / "shot.jpg", "JPEG", quality=90)
    import_dir(client, src)
    return client.get("/api/media").json()["items"][0]["id"]


def stored_fields(client, media_id):
    return client.post("/api/fileinfo/common", json={"ids": [media_id]}, headers=HEADERS).json()["fields"]


def test_sidecar_written_by_the_engine_restores_every_field_after_a_wipe(client, one_photo):
    from app.services import xmpsvc

    saved = client.post("/api/fileinfo", json={"ids": [one_photo], "fields": IPTC}, headers=HEADERS)
    assert saved.status_code == 200
    client.patch(f"/api/media/{one_photo}/meta", json={"rating": 3, "label": "blue"}, headers=HEADERS)
    keywords = client.post("/api/media/keywords", json={"ids": [one_photo], "add": ["Trips"]}, headers=HEADERS)
    assert keywords.status_code == 200
    expected = stored_fields(client, one_photo)
    assert all(expected.get(k) == v for k, v in IPTC.items())
    job = client.post("/api/xmp/write", json={"ids": [one_photo]}, headers=HEADERS).json()["job_id"]
    assert wait_job(client, job)["counts"]["written"] == 1
    from app.db import q1
    from app.services import libraryfs

    path = libraryfs.abs_path(q1("SELECT rel_path FROM media WHERE id=?", (one_photo,))["rel_path"])
    assert os.path.isfile(xmpsvc.sidecar_for(path))
    client.post("/api/fileinfo", json={"ids": [one_photo], "fields": {k: "" for k in IPTC}}, headers=HEADERS)
    assert stored_fields(client, one_photo).get("headline", "") == ""
    assert client.post("/api/xmp/read", json={"ids": [one_photo]}, headers=HEADERS).json() == {"read": 1}
    assert stored_fields(client, one_photo) == expected
    row = client.get(f"/api/media/{one_photo}").json()
    assert row["rating"] == 3 and row["label"] == "blue"


FOREIGN_SIDECAR = """<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="Other Toolkit 1.0">
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
<rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/"
 xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmp:Rating="2" crs:Exposure2012="+0.75" crs:Temperature="5600">
<crs:ToneCurvePV2012><rdf:Seq><rdf:li>0, 0</rdf:li><rdf:li>255, 255</rdf:li></rdf:Seq></crs:ToneCurvePV2012>
<dc:subject><rdf:Bag><rdf:li>Beach</rdf:li></rdf:Bag></dc:subject>
</rdf:Description>
</rdf:RDF>
</x:xmpmeta>
"""


def disk_file(tmp_path, sidecar_text=None):
    folder = tmp_path / "disk"
    folder.mkdir()
    photo = folder / "IMG_1.jpg"
    pattern(64, 48).save(photo, "JPEG")
    side = folder / "IMG_1.xmp"
    if sidecar_text is not None:
        side.write_text(sidecar_text, encoding="utf-8")
    return photo, side


def test_disk_rating_keeps_other_tools_settings_in_the_sidecar(client, tmp_path):
    from app.services import xmpsvc

    photo, side = disk_file(tmp_path, FOREIGN_SIDECAR)
    res = client.post("/api/disk/meta", json={"paths": [str(photo)], "rating": 5, "label": "green", "keywords": ["Sunset"]},
                      headers=HEADERS)
    assert res.status_code == 200 and res.json()["written"] == 1
    text = side.read_text(encoding="utf-8")
    assert 'Exposure2012="+0.75"' in text and 'Temperature="5600"' in text
    assert "ToneCurvePV2012" in text and "255, 255" in text
    assert "Other Toolkit 1.0" in text
    parsed = xmpsvc.parse_xmp(text)
    assert parsed["rating"] == 5 and parsed["label"] == "Green"
    assert sorted(parsed["keywords"]) == ["Beach", "Sunset"]


def test_disk_rating_leaves_an_unreadable_sidecar_alone(client, tmp_path):
    photo, side = disk_file(tmp_path, "<x:xmpmeta not closed")
    res = client.post("/api/disk/meta", json={"paths": [str(photo)], "rating": 3}, headers=HEADERS)
    assert res.status_code == 200 and res.json()["written"] == 0
    assert side.read_text(encoding="utf-8") == "<x:xmpmeta not closed"


def test_disk_rating_writes_a_new_sidecar_when_none_exists(client, tmp_path):
    from app.services import xmpsvc

    photo, side = disk_file(tmp_path)
    res = client.post("/api/disk/meta", json={"paths": [str(photo)], "rating": 4}, headers=HEADERS)
    assert res.status_code == 200 and res.json()["written"] == 1
    assert xmpsvc.parse_xmp(side.read_text(encoding="utf-8"))["rating"] == 4


def test_export_with_sidecars_keeps_a_sidecar_already_in_the_folder(client, tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    pattern(96, 64).save(src / "one.jpg", "JPEG")
    import_dir(client, src)
    media_id = client.get("/api/media").json()["items"][0]["id"]
    dest = tmp_path / "out"
    dest.mkdir()
    (dest / "one.xmp").write_text("existing sidecar", encoding="utf-8")
    res = client.post("/api/export", json={"ids": [media_id], "dest": str(dest), "options": {"sidecar": True}}, headers=HEADERS)
    assert res.status_code == 202
    assert wait_job(client, res.json()["job_id"])["phase"] == "done"
    assert (dest / "one.xmp").read_text(encoding="utf-8") == "existing sidecar"
    images = sorted(p.name for p in dest.iterdir() if p.suffix == ".jpg")
    assert len(images) == 1
    assert (dest / (os.path.splitext(images[0])[0] + ".xmp")).is_file()


def test_disk_rating_leaves_a_sidecar_in_another_encoding_alone(client, tmp_path):
    photo, side = disk_file(tmp_path)
    raw = FOREIGN_SIDECAR.replace("Beach", "Plage dété").encode("latin-1")
    side.write_bytes(raw)
    res = client.post("/api/disk/meta", json={"paths": [str(photo)], "rating": 3}, headers=HEADERS)
    assert res.status_code == 200 and res.json()["written"] == 0
    assert side.read_bytes() == raw


def test_a_sidecar_with_its_own_prefixes_does_not_change_the_next_one():
    from app.services import xmpsvc

    older = FOREIGN_SIDECAR.replace("xmlns:xmp=", "xmlns:xap=").replace("xmp:Rating", "xap:Rating")
    first = xmpsvc.merge_packet(older, rating=4)
    assert "xap:Rating=\"4\"" in first
    second = xmpsvc.merge_packet(FOREIGN_SIDECAR, rating=1)
    assert "xmp:Rating=\"1\"" in second and "xap:" not in second
