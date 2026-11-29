import base64
import io
import json
import os
import struct
import zipfile

import numpy as np
from PIL import Image

from tests.conftest import HEADERS, import_dir

CUBE_V = np.array([[x, y, z] for x in (0, 2) for y in (0, 1) for z in (0, 3)], dtype=np.float32)
CUBE_QUADS = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
CUBE_T = np.array([t for q in CUBE_QUADS for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))], dtype=np.uint32)


def stl(path):
    body = b"".join(struct.pack("<3f", 0, 0, 0) + CUBE_V[list(t)].astype("<f4").tobytes() + b"\x00\x00" for t in CUBE_T)
    path.write_bytes(b"\x00" * 80 + struct.pack("<I", len(CUBE_T)) + body)


def obj(path):
    lines = ["mtllib parts.mtl", "o Block", "usemtl Steel"] + [f"v {x} {y} {z}" for x, y, z in CUBE_V]
    lines += ["usemtl Paint"] + [f"f {' '.join(str(i + 1) for i in q)}" for q in CUBE_QUADS]
    path.write_text("\n".join(lines))


def ply_ascii(path):
    head = f"ply\nformat ascii 1.0\nelement vertex 8\nproperty float x\nproperty float y\nproperty float z\nelement face 6\nproperty list uchar int vertex_indices\nend_header\n"
    path.write_text(head + "\n".join(" ".join(map(str, v)) for v in CUBE_V) + "\n" + "\n".join("4 " + " ".join(map(str, q)) for q in CUBE_QUADS) + "\n")


def ply_binary(path):
    head = b"ply\nformat binary_little_endian 1.0\nelement vertex 8\nproperty float x\nproperty float y\nproperty float z\nelement face 6\nproperty list uchar int vertex_indices\nend_header\n"
    faces = b"".join(struct.pack("<B4i", 4, *q) for q in CUBE_QUADS)
    path.write_bytes(head + CUBE_V.astype("<f4").tobytes() + faces)


def gltf_doc(buffer_uri=None):
    positions, indices = CUBE_V.astype("<f4").tobytes(), CUBE_T.astype("<u4").tobytes()
    doc = {"asset": {"version": "2.0", "generator": "test"}, "materials": [{"name": "Brass"}],
           "buffers": [{"byteLength": len(positions) + len(indices)}],
           "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(positions)},
                           {"buffer": 0, "byteOffset": len(positions), "byteLength": len(indices)}],
           "accessors": [{"bufferView": 0, "componentType": 5126, "count": 8, "type": "VEC3", "min": [0, 0, 0], "max": [2, 1, 3]},
                         {"bufferView": 1, "componentType": 5125, "count": len(CUBE_T) * 3, "type": "SCALAR"}],
           "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}]}
    if buffer_uri:
        doc["buffers"][0]["uri"] = "data:application/octet-stream;base64," + base64.b64encode(positions + indices).decode()
    return doc, positions + indices


def glb(path):
    doc, binary = gltf_doc()
    text = json.dumps(doc).encode()
    text += b" " * (-len(text) % 4)
    chunks = struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(binary), 0x004E4942) + binary
    path.write_bytes(b"glTF" + struct.pack("<II", 2, 12 + len(chunks)) + chunks)


def usda_text():
    pts = ", ".join(f"({x}, {y}, {z})" for x, y, z in CUBE_V)
    return ('#usda 1.0\ndef Xform "Root" {\n def Mesh "Box" {\n  int[] faceVertexCounts = [4, 4, 4, 4, 4, 4]\n'
            f'  int[] faceVertexIndices = [{", ".join(str(i) for q in CUBE_QUADS for i in q)}]\n  point3f[] points = [{pts}]\n }}\n'
            ' def Material "Clay" {}\n}\n')


def step(path):
    pts = "\n".join(f"#{n}=CARTESIAN_POINT('',({x}.,{y}.,{z}.));" for n, (x, y, z) in enumerate(CUBE_V.astype(int), start=10))
    path.write_text("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('part'),'2;1');\nFILE_NAME('part.stp','2026-01-01',(''),(''),'','','');\n"
                    "FILE_SCHEMA(('AUTOMOTIVE_DESIGN'));\nENDSEC;\nDATA;\n#1=SI_UNIT(.MILLI.,.METRE.);\n" + pts +
                    "\n#30=ADVANCED_FACE('',(),#1,.T.);\n#31=MANIFOLD_SOLID_BREP('',#1);\nENDSEC;\nEND-ISO-10303-21;\n")


def iges(path):
    def card(text, sec, n):
        return f"{text:<72}{sec}{n:>7}"

    lines = [card("test", "S", 1), card("1H,,1H;;", "G", 1),
             card("     116       1       0       0       0       0       0       000000001", "D", 1),
             card("     116       0       0       1       0                               0", "D", 2),
             card("116,1.0,2.0,3.0;", "P", 1), card("S      1G      1D      2P      1", "T", 1)]
    path.write_text("\n".join(lines) + "\n")


WRITERS = {
    "cube.stl": stl, "cube.obj": obj, "cube.ply": ply_ascii, "bin.ply": ply_binary, "cube.glb": glb,
    "cube.gltf": lambda p: p.write_text(json.dumps(gltf_doc(buffer_uri=True)[0])),
    "box.usda": lambda p: p.write_text(usda_text()),
    "box.usdz": None,
    "part.step": step, "part.igs": iges,
    "rig.fbx": lambda p: p.write_bytes(b"Kaydara FBX Binary  \x00\x1a\x00" + struct.pack("<I", 7400) + b"\x00" * 64),
    "cache.abc": lambda p: p.write_bytes(b"Ogawa\xff\x00\x01" + b"\x00" * 32),
}


def models(client, tmp_path):
    from app.services import assetwork

    src = tmp_path / "src"
    os.makedirs(src)
    for name, writer in WRITERS.items():
        if name == "box.usdz":
            with zipfile.ZipFile(src / name, "w") as archive:
                archive.writestr("box.usda", usda_text())
        else:
            writer(src / name)
    import_dir(client, src)
    assetwork.drain()
    return {i["name"]: i for i in client.get("/api/media", params={"filter": "models", "limit": 1000}).json()["items"]}


def test_every_3d_type_imports_with_facts(client, tmp_path):
    found = models(client, tmp_path)
    assert set(found) == set(WRITERS)
    for name in ("cube.stl", "cube.obj", "cube.ply", "bin.ply", "cube.glb", "cube.gltf", "box.usda", "box.usdz"):
        item = found[name]
        assert item["asset"]["triangles"] == 12, (name, item["asset"])
        assert item["asset"]["size"] == [2.0, 1.0, 3.0], (name, item["asset"])
    assert found["cube.obj"]["asset"]["materials"] == ["Paint", "Steel"]
    assert found["cube.glb"]["asset"]["materials"] == ["Brass"] and found["cube.glb"]["asset"]["units"] == "m"
    assert found["box.usda"]["asset"]["materials"] == ["Clay"]
    step_facts = found["part.step"]["asset"]
    assert step_facts["points"] == 8 and step_facts["units"] == "mm" and step_facts["faces"] == 1 and step_facts["size"] == [2.0, 1.0, 3.0]
    assert found["part.igs"]["asset"]["entities"] == 1 and found["part.igs"]["asset"]["points"] == 1
    assert found["rig.fbx"]["asset"]["format"].startswith("FBX (binary 7.4") and found["cache.abc"]["asset"]["format"] == "Alembic (Ogawa)"
    assert all(item["preview_state"] == 1 for item in found.values())
    assert client.get("/api/summary").json()["models"] == len(WRITERS)


def test_model_thumbnail_draws_the_shape_and_mesh_feeds_the_viewer(client, tmp_path):
    found = models(client, tmp_path)
    glb_item = found["cube.glb"]
    thumb = client.get(f"/api/media/{glb_item['id']}/thumb", params={"s": 384}).content
    with Image.open(io.BytesIO(thumb)) as img:
        centre = img.convert("RGB").getpixel((img.width // 2, img.height // 2))
    assert sum(centre) > 300
    mesh = client.get(f"/api/media/{glb_item['id']}/mesh").json()
    assert len(mesh["indices"]) == 36 and len(mesh["positions"]) == 24 and mesh["points"] is False
    assert max(abs(v) for v in mesh["positions"]) <= 0.5001
    assert client.get(f"/api/media/{found['rig.fbx']['id']}/mesh").status_code == 404
    assert client.get(f"/api/media/{found['part.step']['id']}/mesh").json()["points"] is True
    token = client.post("/api/vault/setup", json={"passkey": "vaultkey9"}, headers=HEADERS).json()["token"]
    assert client.post(f"/api/media/{glb_item['id']}/hide", headers=HEADERS).status_code == 200
    sealed = client.get(f"/api/media/{glb_item['id']}/mesh", headers={**HEADERS, "x-dam-vault": token})
    assert sealed.status_code == 200 and sealed.headers["cache-control"] == "no-store" and len(sealed.json()["indices"]) == 36


def test_bad_models_do_not_stop_the_worker(client, tmp_path):
    from app.services import assetwork

    src = tmp_path / "src"
    os.makedirs(src)
    (src / "junk.glb").write_bytes(b"glTF" + b"\xff" * 40)
    (src / "junk.ply").write_bytes(b"ply\nformat binary_little_endian 1.0\nelement vertex 99\nproperty float x\nend_header\n")
    obj(src / "fine.obj")
    import_dir(client, src)
    assetwork.drain()
    found = {i["name"]: i for i in client.get("/api/media", params={"filter": "models"}).json()["items"]}
    assert found["fine.obj"]["asset"]["triangles"] == 12
    assert "note" in found["junk.glb"]["asset"] or "error" in found["junk.glb"]["asset"]
    assert found["junk.ply"]["preview_state"] == 1


def test_model_readers_stop_at_their_caps(monkeypatch):
    import time

    import pytest

    from app.services import modelres

    monkeypatch.setattr(modelres, "MAX_POINTS", 1000)
    monkeypatch.setattr(modelres, "MAX_VERTS", 1000)
    started = time.monotonic()
    many_points = b"ISO-10303-21;\nDATA;\n" + b"#1=CARTESIAN_POINT('',(1.,2.,3.));\n" * 200000
    with pytest.raises(modelres.ModelError):
        modelres.read_step(many_points)
    with pytest.raises(modelres.ModelError):
        modelres.read_obj(b"v 0 0 0\n" * 200000)
    with pytest.raises(modelres.ModelError):
        modelres.read_usd(("point3f[] points = [" + "(1, 2, 3), " * 200000 + "]\nint[] faceVertexCounts = [3]\nint[] faceVertexIndices = [0, 1, 2]").encode(), "usda")
    assert time.monotonic() - started < 5
    assert modelres.mesh_from_bytes(b"\x00" * (modelres.REQUEST_READ + 1), "stl") is None


def test_gltf_accessor_bounds():
    import pytest

    from app.services import modelres

    doc, binary = gltf_doc()
    assert modelres._accessor(doc, 0, binary).shape == (8, 3)
    interleaved = np.concatenate([CUBE_V, np.zeros((8, 1), np.float32)], axis=1).astype("<f4").tobytes()
    strided = {**doc, "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(interleaved), "byteStride": 16}],
               "buffers": [{"byteLength": len(interleaved)}]}
    assert np.allclose(modelres._accessor(strided, 0, interleaved), CUBE_V)
    for stride in (8, 256, 14):
        bad = {**strided, "bufferViews": [{**strided["bufferViews"][0], "byteStride": stride}]}
        with pytest.raises(modelres.ModelError):
            modelres._accessor(bad, 0, interleaved)
    for count in (0, modelres.MAX_COUNT + 1):
        bad = {**doc, "accessors": [{**doc["accessors"][0], "count": count}, doc["accessors"][1]]}
        with pytest.raises(modelres.ModelError):
            modelres._accessor(bad, 0, binary)


def test_model_totals_are_capped_before_they_grow(monkeypatch):
    import time

    import pytest

    from app.services import modelres

    started = time.monotonic()
    doc, binary = gltf_doc()
    many = {**doc, "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}] * (modelres.MAX_MESHES + 1)}
    with pytest.raises(modelres.ModelError):
        modelres.read_gltf(json.dumps({**many, "buffers": [{"byteLength": len(binary), "uri": "data:;base64," + base64.b64encode(binary).decode()}]}).encode())
    prims = {**doc, "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}] * (modelres.MAX_PRIMITIVES + 1)}]}
    with pytest.raises(modelres.ModelError):
        modelres.read_gltf(json.dumps({**prims, "buffers": [{"byteLength": len(binary), "uri": "data:;base64," + base64.b64encode(binary).decode()}]}).encode())
    monkeypatch.setattr(modelres, "MAX_VERTS", 20)
    small = {**doc, "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}] * 3}],
             "buffers": [{"byteLength": len(binary), "uri": "data:;base64," + base64.b64encode(binary).decode()}]}
    with pytest.raises(modelres.ModelError):
        modelres.read_gltf(json.dumps(small).encode())
    huge_face = b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf " + b" ".join(b"1" for _ in range(500000)) + b"\n"
    with pytest.raises(modelres.ModelError):
        modelres.read_obj(huge_face)
    usd = "point3f[] points = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]\nint[] faceVertexCounts = [100000]\nint[] faceVertexIndices = [" + ", ".join("0" for _ in range(100000)) + "]"
    with pytest.raises(modelres.ModelError):
        modelres.read_usd(usd.encode(), "usda")
    assert time.monotonic() - started < 5
