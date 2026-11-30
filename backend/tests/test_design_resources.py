import io
import json
import os
import struct
import zipfile

import numpy as np
import pytest
from PIL import Image

from tests.conftest import HEADERS, import_dir


def make_font(path, family="Test Sans", style="Bold", flavor=None):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import TTFont

    def box():
        pen = TTGlyphPen(None)
        pen.moveTo((100, 0))
        pen.lineTo((100, 700))
        pen.lineTo((500, 700))
        pen.lineTo((500, 0))
        pen.closePath()
        return pen.glyph()

    names = [".notdef", "A", "a", "space"]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({65: "A", 97: "a", 32: "space"})
    fb.setupGlyf({n: box() for n in names})
    fb.setupHorizontalMetrics({n: (600, 100) for n in names})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family, "styleName": style, "designer": "A Tester"})
    fb.setupOS2()
    fb.setupPost()
    fb.save(str(path))
    if flavor:
        font = TTFont(str(path))
        font.flavor = flavor
        font.save(str(path))
    return path


def cube_text(size=2, invert=False):
    rows = [f"LUT_3D_SIZE {size}", 'TITLE "Flip"']
    for b in range(size):
        for g in range(size):
            for r in range(size):
                vals = [r / (size - 1), g / (size - 1), b / (size - 1)]
                rows.append(" ".join(f"{1 - v if invert else v:.4f}" for v in vals))
    return "\n".join(rows) + "\n"


def ase_bytes(colours):
    blocks = b""
    for name, model, values in colours:
        encoded = (name + "\x00").encode("utf-16-be")
        body = struct.pack(">H", len(name) + 1) + encoded + model.encode() + struct.pack(f">{len(values)}f", *values) + struct.pack(">H", 2)
        blocks += struct.pack(">HI", 1, len(body)) + body
    return b"ASEF" + struct.pack(">HHI", 1, 0, len(colours)) + blocks


def lottie_doc(**extra):
    return {"v": "5.7.4", "fr": 30, "ip": 0, "op": 60, "w": 320, "h": 180, "nm": "Bounce", "layers": [{"ty": 4}], **extra}


def resources(client):
    return {i["name"]: i for i in client.get("/api/media", params={"filter": "resources", "limit": 1000}).json()["items"]}


def imported(client, tmp_path, files):
    from app.services import assetwork

    src = tmp_path / "src"
    os.makedirs(src, exist_ok=True)
    for name, writer in files.items():
        writer(src / name)
    import_dir(client, src)
    assetwork.drain()
    return resources(client)


def test_fonts_in_every_flavour(client, tmp_path):
    found = imported(client, tmp_path, {"a.ttf": make_font, "b.woff": lambda p: make_font(p, flavor="woff"),
                                        "c.woff2": lambda p: make_font(p, family="Wide", flavor="woff2"),
                                        "d.otf": lambda p: make_font(p, family="Other")})
    assert set(found) == {"a.ttf", "b.woff", "c.woff2", "d.otf"}
    a = found["a.ttf"]
    assert a["subkind"] == "font" and a["asset"]["family"] == "Test Sans" and a["asset"]["style"] == "Bold"
    assert a["asset"]["glyphs"] == 4 and a["asset"]["designer"] == "A Tester" and a["title"] == "Test Sans Bold"
    assert found["c.woff2"]["asset"]["format"] == "WOFF2" and found["c.woff2"]["preview_state"] == 1
    spec = {"rules": [{"field": "flag", "value": "font"}, {"field": "title", "op": "contains", "value": "Wide"}]}
    assert [m["name"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]] == ["c.woff2"]
    assert client.get("/api/summary").json()["resources"] == 4


def test_lut_parsing_and_before_after(client, tmp_path):
    from app.services import lutres

    table, meta = lutres.parse_cube(cube_text(3, invert=True))
    out = lutres.apply(table, np.array([[[0.2, 0.5, 0.9]]], dtype=np.float32))
    assert np.allclose(out[0, 0], [0.8, 0.5, 0.1], atol=1e-3) and meta["size"] == 3
    lines = ["0 1023"] + [f"{1023 - r * 1023} {g * 1023} {b * 1023}" for r in range(2) for g in range(2) for b in range(2)]
    table3, meta3 = lutres.parse_3dl("\n".join(lines))
    out3 = lutres.apply(table3, np.array([[[0.0, 0.0, 0.0]]], dtype=np.float32))
    assert np.allclose(out3[0, 0], [1.0, 0.0, 0.0], atol=1e-3) and meta3["format"] == "3DL (10-bit)"
    found = imported(client, tmp_path, {"flip.cube": lambda p: p.write_text(cube_text(2, invert=True)),
                                        "bad.cube": lambda p: p.write_text("LUT_3D_SIZE 4\n0 0 0\n")})
    flip = found["flip.cube"]
    assert flip["asset"]["type"] == "3D" and flip["title"] == "Flip" and flip["preview_state"] == 1
    thumb = client.get(f"/api/media/{flip['id']}/thumb", params={"s": 768}).content
    with Image.open(io.BytesIO(thumb)) as img:
        left = img.convert("RGB").getpixel((img.width // 8, int(img.height * 0.55)))
        right = img.convert("RGB").getpixel((img.width // 2 + img.width // 8, int(img.height * 0.55)))
    assert left[0] < 100 and right[0] > 150
    assert "Expected" in found["bad.cube"]["asset"]["error"] and found["bad.cube"]["preview_state"] == 2


def test_captions_are_searchable_with_cues(client, tmp_path):
    srt = "1\n00:00:01,000 --> 00:00:02,500\nHello <i>harbour</i>\n\n2\n00:01:03,000 --> 00:01:05,000\nGulls at dawn\n"
    vtt = "WEBVTT\nLanguage: fr\n\nNOTE skip me\n\nintro\n00:00.500 --> 00:02.000 align:start\nBonjour\n"
    found = imported(client, tmp_path, {"talk.en.srt": lambda p: p.write_text(srt), "clip.vtt": lambda p: p.write_text(vtt)})
    talk, clip = found["talk.en.srt"], found["clip.vtt"]
    assert talk["asset"]["cues"] == 2 and talk["asset"]["language"] == "en" and talk["duration"] == 65.0
    assert clip["asset"]["format"] == "WebVTT" and clip["asset"]["language"] == "fr" and clip["asset"]["cues"] == 1
    spec = {"rules": [{"field": "text", "op": "contains", "value": "gulls"}]}
    assert [m["name"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]] == ["talk.en.srt"]
    cues = client.get(f"/api/media/{talk['id']}/cues").json()["cues"]
    assert cues[0] == {"start": 1.0, "end": 2.5, "text": "Hello harbour"}


def test_palette_swatches(client, tmp_path):
    colours = [("Signal", "RGB ", [1.0, 0.0, 0.0]), ("Ink", "CMYK", [0.0, 0.0, 0.0, 1.0]), ("Paper", "Gray", [1.0]),
               ("Mid", "LAB ", [0.5, 0.0, 0.0])]
    found = imported(client, tmp_path, {"brand.ase": lambda p: p.write_bytes(ase_bytes(colours))})
    pal = found["brand.ase"]
    hexes = [s["hex"] for s in pal["asset"]["swatches"]]
    assert hexes[:3] == ["#ff0000", "#000000", "#ffffff"] and pal["asset"]["colours"] == 4
    grey = int(hexes[3][1:3], 16)
    assert 110 < grey < 125 and hexes[3][1:3] == hexes[3][3:5]


def test_lottie_json_dotlottie_and_plain_json(client, tmp_path):
    def dotlottie(path):
        png = io.BytesIO()
        Image.new("RGB", (4, 4), (0, 255, 0)).save(png, "PNG")
        doc = lottie_doc(assets=[{"id": "img", "w": 4, "h": 4, "u": "/images/", "p": "a.png"}])
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("manifest.json", json.dumps({"generator": "test", "animations": [{"id": "x"}]}))
            archive.writestr("animations/x.json", json.dumps(doc))
            archive.writestr("images/a.png", png.getvalue())

    found = imported(client, tmp_path, {
        "bounce.json": lambda p: p.write_text(json.dumps(lottie_doc(assets=[{"id": "r", "u": "https://example.invalid/", "p": "x.png"}]))),
        "settings.json": lambda p: p.write_text(json.dumps({"layers": "no", "theme": "dark"})),
        "pack.lottie": dotlottie,
    })
    assert set(found) == {"bounce.json", "pack.lottie"}
    bounce = found["bounce.json"]
    assert bounce["subkind"] == "lottie" and bounce["asset"]["frames"] == 60 and bounce["duration"] == 2.0
    served = client.get(f"/api/media/{bounce['id']}/lottie").json()
    assert served["assets"][0]["u"] == "" and served["assets"][0]["p"] == ""
    pack = client.get(f"/api/media/{found['pack.lottie']['id']}/lottie").json()
    assert pack["assets"][0]["p"].startswith("data:image/png;base64,")
    assert found["pack.lottie"]["asset"]["container"] == "dotLottie"


def test_resources_take_ratings_albums_and_the_vault(client, tmp_path):
    from app.services import assetstore

    found = imported(client, tmp_path, {"a.ttf": make_font})
    media_id = found["a.ttf"]["id"]
    assert client.patch(f"/api/media/{media_id}/meta", json={"rating": 3}, headers=HEADERS).status_code == 200
    album = client.post("/api/albums", json={"name": "Type"}, headers=HEADERS).json()["id"]
    assert client.post(f"/api/albums/{album}/items", json={"media_ids": [media_id]}, headers=HEADERS).json()["added"] == 1
    assert os.path.isfile(assetstore.preview_path(media_id))
    token = client.post("/api/vault/setup", json={"passkey": "vaultkey9"}, headers=HEADERS).json()["token"]
    assert client.post(f"/api/media/{media_id}/hide", headers=HEADERS).status_code == 200
    assert not os.path.exists(assetstore.preview_path(media_id))
    res = client.get(f"/api/media/{media_id}/thumb", headers={**HEADERS, "x-dam-vault": token})
    assert res.status_code == 200 and res.headers["cache-control"] == "no-store"


def test_lottie_inlining_is_capped(monkeypatch):
    from app.services import lottieres

    png = io.BytesIO()
    Image.new("RGB", (4, 4)).save(png, "PNG")

    def pack(doc):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as archive:
            archive.writestr("animations/x.json", json.dumps(doc))
            archive.writestr("images/a.png", png.getvalue())
        return out.getvalue()

    shared = [{"id": f"i{n}", "u": "/images/", "p": "a.png"} for n in range(3)]
    data, _ = lottieres.load_bytes(pack(lottie_doc(assets=shared)))
    assert len({a["p"] for a in data["assets"]}) == 1 and data["assets"][0]["p"].startswith("data:")
    many = [{"id": f"i{n}"} for n in range(lottieres.MAX_ASSETS + 1)]
    assert lottieres.load_bytes(pack(lottie_doc(assets=many)))[0] is None
    monkeypatch.setattr(lottieres, "MAX_INLINE", 10)
    assert lottieres.load_bytes(pack(lottie_doc(assets=shared)))[0] is None


def test_font_names_are_checked_after_decompression(tmp_path):
    from app.services import filestrip

    font = make_font(tmp_path / "f.woff2", family="Plain", flavor="woff2").read_bytes()
    assert filestrip.clean_member("f.woff2", font) == font
    tagged = make_font(tmp_path / "g.woff2", family='x exif:GPSLatitude="1,2N"', flavor="woff2").read_bytes()
    with pytest.raises(filestrip.LocationRemains):
        filestrip.clean_member("g.woff2", tagged)

