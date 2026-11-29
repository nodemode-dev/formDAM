import io
import json
import os
import struct
import subprocess
import zipfile

import numpy as np
import pytest
from PIL import Image

from tests.conftest import HEADERS, import_dir, wait_job
from tests.test_audio_import import needs_ffmpeg
from tests.test_audio_privacy import located_jpeg


def ffmpeg_image(path, codec_args, size="32x24", color="red"):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s={size}:d=1",
                    "-frames:v", "1", *codec_args, str(path)], check=True, capture_output=True)
    return path


def svg_file(path, color="#00ff00"):
    path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="80" height="40"><rect width="80" height="40" fill="{color}"/></svg>')
    return path


def items(client, flt="all"):
    return {i["name"]: i for i in client.get("/api/media", params={"filter": flt, "limit": 1000}).json()["items"]}


def centre(content):
    with Image.open(io.BytesIO(content)) as img:
        return img.convert("RGB").getpixel((img.width // 2, img.height // 2))


def test_new_extensions_classify():
    from app.services import classify

    for ext in ("psd", "psb", "exr", "hdr", "jxl", "svg", "tga", "dpx", "jp2", "ico"):
        assert classify.media_kind(f"a.{ext}")[0] == "image", ext
    for ext in ("mxf", "mpeg", "mpg", "wmv", "flv", "ogv", "r3d", "braw"):
        assert classify.media_kind(f"a.{ext}")[0] == "video", ext


def test_pil_formats_and_svg_import_with_thumbs(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    Image.new("RGB", (30, 20), (0, 0, 255)).save(src / "blue.tga")
    Image.new("RGB", (32, 32), (0, 0, 255)).save(src / "blue.ico")
    Image.new("RGB", (30, 20), (0, 0, 255)).save(src / "blue.jp2")
    svg_file(src / "green.svg")
    import_dir(client, src)
    found = items(client, "photos")
    assert set(found) == {"blue.tga", "blue.ico", "blue.jp2", "green.svg"}
    assert (found["green.svg"]["width"], found["green.svg"]["height"]) == (80, 40)
    for name, want in (("blue.tga", 2), ("green.svg", 1)):
        res = client.get(f"/api/media/{found[name]['id']}/thumb", params={"s": 192})
        assert res.status_code == 200
        pixel = centre(res.content)
        assert pixel[want] > 200 and max(p for i, p in enumerate(pixel) if i != want) < 60, (name, pixel)


def test_svg_original_is_served_inert(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    (src / "x.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><script>alert(1)</script></svg>')
    import_dir(client, src)
    media_id = items(client)["x.svg"]["id"]
    res = client.get(f"/api/media/{media_id}/file")
    assert "sandbox" in res.headers["content-security-policy"] and res.headers["x-content-type-options"] == "nosniff"


@needs_ffmpeg
def test_float_and_film_stills_decode_through_ffmpeg(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    ffmpeg_image(src / "plate.exr", ["-c:v", "exr", "-pix_fmt", "gbrpf32le"])
    ffmpeg_image(src / "plate.hdr", ["-c:v", "hdr", "-pix_fmt", "gbrpf32le"])
    ffmpeg_image(src / "plate.dpx", ["-c:v", "dpx", "-pix_fmt", "rgb48le"])
    import_dir(client, src)
    found = items(client, "photos")
    for name in ("plate.exr", "plate.hdr", "plate.dpx"):
        assert (found[name]["width"], found[name]["height"]) == (32, 24), name
        r, g, b = centre(client.get(f"/api/media/{found[name]['id']}/thumb", params={"s": 192}).content)
        assert r > 150 and g < 90 and b < 90, (name, (r, g, b))


def test_tonemap_and_pfm_parse():
    from app.services import imagex

    header = b"PF\n2 1\n-1.0\n"
    body = np.array([[0.0, 0.0, 0.0, 4.0, 4.0, 4.0]], dtype="<f4").tobytes()
    pixels = imagex.parse_pfm(header + body)
    assert pixels.shape == (1, 2, 3) and pixels[0, 1, 0] == 4.0
    img = imagex.tonemap(pixels)
    assert img.getpixel((0, 0)) == (0, 0, 0) and img.getpixel((1, 0))[0] > 200


def test_psb_falls_back_to_its_embedded_thumbnail():
    from app.services import imagex

    jpeg = io.BytesIO()
    Image.new("RGB", (16, 8), (250, 0, 0)).save(jpeg, "JPEG")
    payload = struct.pack(">IIIIIIHH", 1, 16, 8, 48, 1, 1, 24, 1) + jpeg.getvalue()
    resource = b"8BIM" + struct.pack(">H", 1036) + b"\x00\x00" + struct.pack(">I", len(payload)) + payload
    resource += b"\x00" * (len(payload) % 2)
    header = b"8BPS" + struct.pack(">H", 2) + b"\x00" * 6 + struct.pack(">HIIHH", 3, 800, 1600, 8, 3)
    data = header + struct.pack(">I", 0) + struct.pack(">I", len(resource)) + resource
    thumb = imagex.psd_thumbnail(data)
    assert thumb.size == (16, 8) and thumb.getpixel((8, 4))[0] > 200


@needs_ffmpeg
def test_new_video_containers_and_camera_raw(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    for name, args in (("clip.mpg", ["-c:v", "mpeg2video"]), ("clip.flv", ["-c:v", "flv"]), ("clip.ogv", ["-c:v", "libtheora"])):
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=1:size=64x48:rate=10",
               *args, str(src / name)]
        if subprocess.run(cmd, capture_output=True).returncode != 0:
            os.unlink(src / name) if os.path.exists(src / name) else None
    (src / "a001.r3d").write_bytes(b"RED2" + b"\x00" * 64)
    import_dir(client, src)
    found = items(client, "videos")
    assert "clip.mpg" in found and found["clip.mpg"]["width"] == 64
    raw = found["a001.r3d"]
    assert raw["subkind"] == "camera_raw" and raw["width"] is None
    spec = {"rules": [{"field": "flag", "value": "camera_raw_video"}]}
    assert [m["name"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]] == ["a001.r3d"]
    assert client.get(f"/api/media/{raw['id']}/thumb").status_code == 200
    assert client.get(f"/api/media/{raw['id']}/play").status_code == 415


@needs_ffmpeg
def test_playable_copy_is_cached_and_purged(client, tmp_path):
    from app.routers.assets import play_path

    src = tmp_path / "src"
    os.makedirs(src)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=1:size=64x48:rate=10",
                    "-c:v", "mpeg2video", str(src / "old.mpg")], check=True, capture_output=True)
    import_dir(client, src)
    media_id = items(client, "videos")["old.mpg"]["id"]
    res = client.get(f"/api/media/{media_id}/play")
    if res.status_code == 500:
        pytest.skip("this ffmpeg has no VP8 encoder")
    assert res.status_code == 200 and res.content[:4] == b"\x1a\x45\xdf\xa3" and os.path.isfile(play_path(media_id))
    assert client.post(f"/api/media/{media_id}/trash", headers=HEADERS).status_code == 200
    assert not os.path.exists(play_path(media_id))


def png_frames(folder, count, start=1001, size=(24, 16), color=(10, 200, 10)):
    os.makedirs(folder, exist_ok=True)
    for n in range(start, start + count):
        Image.new("RGB", size, color).save(folder / f"shot_{n:04d}.png")


def test_sequence_grouping_rules():
    from app.services import sequences

    names = [f"render.{n:04d}.exr" for n in (1, 2, 5)] + [f"IMG_{n}.png" for n in (1, 2, 3)] + ["notes.txt"]
    groups, singles = sequences.group("/f", names)
    assert len(groups) == 1 and groups[0].numbers == (1, 2, 5) and groups[0].label() == "render.[0001-0005].exr.zip"
    assert sorted(singles) == ["IMG_1.png", "IMG_2.png", "IMG_3.png", "notes.txt"]
    groups, _ = sequences.group("/f", [f"f{n:03d}.png" for n in range(1, 13)])
    assert len(groups) == 1 and groups[0].first == 1 and groups[0].last == 12
    groups, _ = sequences.group("/f", [f"f{n:03d}.png" for n in range(1, 13) if n != 6])
    assert groups == []


@needs_ffmpeg
def test_exr_folder_imports_as_one_clip(client, tmp_path):
    from app.services import assetwork

    folder = tmp_path / "src" / "plate"
    os.makedirs(folder)
    for n in range(1, 5):
        ffmpeg_image(folder / f"plate.{n:04d}.exr", ["-c:v", "exr", "-pix_fmt", "gbrpf32le"], size="40x20")
    counts = import_dir(client, tmp_path / "src")
    assert counts["imported"] == 1
    assetwork.drain()
    clip = items(client, "sequences")["plate.[0001-0004].exr.zip"]
    assert clip["kind"] == "sequence" and clip["subkind"] == "exr" and clip["pages"] == 4
    assert (clip["width"], clip["height"]) == (40, 20) and abs(clip["duration"] - 4 / clip["asset"]["rate"]) < 1e-3
    assert clip["asset"]["first"] == 1 and clip["asset"]["last"] == 4 and clip["asset"]["rate_from"] in ("file", "default")
    assert client.get("/api/summary").json()["sequences"] == 1
    r, g, b = centre(client.get(f"/api/media/{clip['id']}/thumb", params={"s": 192}).content)
    assert r > 150 and g < 90


def test_png_sequence_export_drops_frame_locations(client, tmp_path):
    from app.services import assetwork, gpsscrub

    folder = tmp_path / "src" / "shots"
    png_frames(folder, 10)
    gps = located_jpeg(tmp_path / "loc.jpg")
    with Image.open(gps) as located:
        exif = located.getexif()
    Image.new("RGB", (24, 16)).save(folder / "shot_1005.png", exif=exif)
    import_dir(client, tmp_path / "src")
    assetwork.drain()
    clip = items(client, "sequences")["shot.[1001-1010].png.zip"]
    dest = tmp_path / "out"
    job = client.post("/api/export", json={"ids": [clip["id"]], "dest": str(dest), "options": {"location": False}}, headers=HEADERS).json()["job_id"]
    assert wait_job(client, job)["phase"] == "done"
    with zipfile.ZipFile(dest / clip["name"]) as archive:
        assert archive.testzip() is None and len(archive.namelist()) == 10
        frame = archive.read("shot_1005.png")
    probe = tmp_path / "frame.png"
    probe.write_bytes(frame)
    assert gpsscrub.has_gps(str(probe)) is not True


def test_svg_never_loads_local_files(client, tmp_path):
    from app.services import imagex

    secret = tmp_path / "secret.png"
    Image.new("RGB", (80, 40), (255, 0, 0)).save(secret)
    blank = '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="80" height="40">'
    refs = [
        f'<image href="{secret}" width="80" height="40"/>',
        f'<image xlink:href="file://{secret}" width="80" height="40"/>',
        f'<filter id="f"><feImage href="file://{secret}"/></filter><rect width="80" height="40" filter="url(#f)"/>',
        f'<style>@import url(file://{secret});</style>',
        f'<rect width="80" height="40" style="fill: url(file://{secret})"/>',
    ]
    for ref in refs:
        img = imagex.render_svg(f"{blank}{ref}</svg>".encode(), 80)
        assert img is None or max(img.convert("RGBA").getpixel((40, 20))[:3]) < 30 or img.getpixel((40, 20))[3] == 0, ref
    doctype = f'<!DOCTYPE svg [<!ENTITY x SYSTEM "file://{secret}">]>{blank}<text>&x;</text></svg>'
    assert imagex.render_svg(doctype.encode(), 80) is None
    kept = imagex.sanitise_svg(f'{blank}<defs><rect id="r" width="8" height="8"/></defs><use href="#r"/></svg>'.encode())
    assert b'href="#r"' in kept
