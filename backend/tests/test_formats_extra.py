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


def test_sequence_grouping_rules(tmp_path):
    from app.services import sequences

    names = [f"render.{n:04d}.exr" for n in (1, 2, 5)] + [f"IMG_{n}.png" for n in (1, 2, 3)] + ["notes.txt"]
    groups, singles = sequences.group("/f", names)
    assert len(groups) == 1 and groups[0].numbers == (1, 2, 5) and groups[0].label() == "render.[0001-0005].exr.zip"
    assert sorted(singles) == ["IMG_1.png", "IMG_2.png", "IMG_3.png", "notes.txt"]
    for n in range(1, 13):
        Image.new("RGB", (8, 6)).save(tmp_path / f"f{n:04d}.png")
        Image.new("RGB", (8, 6)).save(tmp_path / f"scan{n:03d}.png")
        Image.new("RGB", (8, 6 + n % 2)).save(tmp_path / f"mixed{n:04d}.png")
    frames = [f"f{n:04d}.png" for n in range(1, 13)]
    groups, _ = sequences.group(str(tmp_path), frames)
    assert len(groups) == 1 and groups[0].first == 1 and groups[0].last == 12
    assert sequences.group(str(tmp_path), [f for f in frames if f != "f0006.png"])[0] == []
    assert sequences.group(str(tmp_path), [f"scan{n:03d}.png" for n in range(1, 13)])[0] == []
    assert sequences.group(str(tmp_path), [f"mixed{n:04d}.png" for n in range(1, 13)])[0] == []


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


def exr_with_location(path):
    from app.services import filestrip

    data = path.read_bytes()
    attr = b"latitude\x00float\x00" + struct.pack("<I", 4) + struct.pack("<f", 51.5)
    attr += b"longitude\x00float\x00" + struct.pack("<I", 4) + struct.pack("<f", -0.12)
    located = data[:8] + attr + data[8:]
    assert filestrip.exr_located(located)
    path.write_bytes(located)
    return path


def test_exr_header_parser_stops_on_bad_sizes():
    from app.services import filestrip

    head = b"\x76\x2f\x31\x01\x02\x00\x00\x00"
    for size in (b"\xff\xff\xff\xff", struct.pack("<I", 10 ** 6)):
        attrs, complete = filestrip.exr_header(head + b"name\x00float\x00" + size + b"\x00" * 4)
        assert complete is False
    attrs, complete = filestrip.exr_header(head + b"a\x00int\x00" + struct.pack("<I", 4) + b"\x01\x00\x00\x00\x00")
    assert complete is True and attrs[0][:2] == ("a", "int")
    with pytest.raises(filestrip.LocationRemains):
        filestrip.clean_member("x.exr", head + b"latitude\x00float\x00\xff\xff\xff\xff")
    with pytest.raises(filestrip.LocationRemains):
        filestrip.clean_member("x.jpg", b"not a picture at all")
    part = b"a\x00int\x00" + struct.pack("<I", 4) + b"\x01\x00\x00\x00\x00"
    located = b"latitude\x00float\x00" + struct.pack("<I", 4) + b"\x00\x00\x80\x3f\x00"
    multi = b"\x76\x2f\x31\x01\x02\x10\x00\x00"
    assert filestrip.exr_located(multi + part + located + b"\x00")
    assert not filestrip.exr_located(multi + part + part + b"\x00")
    assert filestrip.exr_located(multi + part + located)


@needs_ffmpeg
def test_exr_sequence_export_wipes_frame_locations(client, tmp_path):
    from app.services import assetwork, filestrip

    folder = tmp_path / "src" / "plate"
    os.makedirs(folder)
    for n in range(1, 4):
        exr_with_location(ffmpeg_image(folder / f"plate.{n:04d}.exr", ["-c:v", "exr", "-pix_fmt", "gbrpf32le"]))
    import_dir(client, tmp_path / "src")
    assetwork.drain()
    clip = items(client, "sequences")["plate.[0001-0003].exr.zip"]
    dest = tmp_path / "out"
    job = client.post("/api/export", json={"ids": [clip["id"]], "dest": str(dest), "options": {"location": False}}, headers=HEADERS).json()["job_id"]
    assert wait_job(client, job)["phase"] == "done"
    with zipfile.ZipFile(dest / clip["name"]) as archive:
        frames = [archive.read(n) for n in archive.namelist()]
    assert len(frames) == 3 and not any(filestrip.exr_located(f) for f in frames)
    assert all(b"latitude" not in f[:512] for f in frames)


def test_file_kinds_fail_closed_on_location(tmp_path):
    from app.services import filestrip, gpsscrub

    located = located_jpeg(tmp_path / "loc.jpg").read_bytes()
    good = tmp_path / "good.fcad"
    with zipfile.ZipFile(good, "w") as archive:
        archive.writestr("manifest.json", json.dumps({"title": "x"}))
        archive.writestr("assets/photo.jpg", located)
    row = {"kind": "project", "lat": None}
    out = tmp_path / "good-out.fcad"
    filestrip.strip_file(row, str(good), str(out))
    with zipfile.ZipFile(out) as archive:
        photo = archive.read("assets/photo.jpg")
    probe = tmp_path / "probe.jpg"
    probe.write_bytes(photo)
    assert gpsscrub.has_gps(str(probe)) is False
    bad = tmp_path / "bad.fcad"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("assets/photo.jpg", b"\xff\xd8 broken")
    with pytest.raises(filestrip.LocationRemains):
        filestrip.strip_file(row, str(bad), str(tmp_path / "bad-out.fcad"))
    assert not os.path.exists(tmp_path / "bad-out.fcad")
    for member, body in (("a.bin", b"\x00\x01"), ("doc.xml", b'<x exif:GPSLatitude = \'51,30N\'/>'),
                         ("doc.xml", b"<exif:gpsdestlongitude>  0,7W</exif:gpsdestlongitude>"),
                         ("doc.xml", '<x exif:GPSLongitude="1,2E"/>'.encode("utf-16-le"))):
        odd = tmp_path / "odd.fdoc"
        with zipfile.ZipFile(odd, "w") as archive:
            archive.writestr(member, body)
        with pytest.raises(filestrip.LocationRemains):
            filestrip.strip_file(row, str(odd), str(tmp_path / "odd-out.fdoc"))
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as archive:
        archive.writestr("photo.jpg", located)
    nested = tmp_path / "nested.formpkg"
    with zipfile.ZipFile(nested, "w") as archive:
        archive.writestr("payload.zip", inner.getvalue())
        archive.writestr("readme.txt", "<x exif:GPSLatitude=\"   \"/>")
    filestrip.strip_file(row, str(nested), str(tmp_path / "nested-out.formpkg"))
    with zipfile.ZipFile(tmp_path / "nested-out.formpkg") as archive:
        with zipfile.ZipFile(io.BytesIO(archive.read("payload.zip"))) as payload:
            probe.write_bytes(payload.read("photo.jpg"))
    assert gpsscrub.has_gps(str(probe)) is False
    plain = tmp_path / "notes.srt"
    plain.write_text("1\n00:00:01,000 --> 00:00:02,000\nhello\n")
    with pytest.raises(filestrip.LocationRemains):
        filestrip.strip_file({"kind": "resource", "lat": 10.0, "name": "notes.srt"}, str(plain), str(tmp_path / "n.srt"))
    assert not os.path.exists(tmp_path / "n.srt")
    filestrip.strip_file({"kind": "resource", "lat": None, "name": "notes.srt"}, str(plain), str(tmp_path / "n.srt"))
    clean_jpg = tmp_path / "clean.jpg"
    Image.new("RGB", (8, 8)).save(clean_jpg)
    filestrip.strip_file({"kind": "resource", "lat": 5.0, "name": "clean.jpg"}, str(clean_jpg), str(tmp_path / "c.jpg"))
    blob = tmp_path / "scene.bin"
    blob.write_bytes(b"\x00\x01binary")
    for lat in (None, 1.0):
        with pytest.raises(filestrip.LocationRemains):
            filestrip.strip_file({"kind": "model", "lat": lat, "name": "scene.bin"}, str(blob), str(tmp_path / "s.bin"))
    assert not os.path.exists(tmp_path / "s.bin")
    with pytest.raises(filestrip.LocationRemains):
        filestrip.clean_member("shot.png", b"\x89PNG\r\n\x1a\n broken")
    with pytest.raises(filestrip.LocationRemains):
        filestrip.clean_member("x.json", b'{"exif:GPSLatitude": "1"} <x exif:GPSLatitude="51,3N"/>')
    assert filestrip.clean_member("p.fdec", b'{"manifest": {"title": "x"}}').startswith(b"{")


def located_pdf(tmp_path, encrypt=False):
    from pypdf import PdfWriter
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, StreamObject

    jpeg = located_jpeg(tmp_path / "inside.jpg").read_bytes()
    writer = PdfWriter()
    page = writer.add_blank_page(200, 200)
    xmp = DecodedStreamObject()
    xmp.set_data(b'<x:xmpmeta><rdf:Description exif:GPSLatitude="51,30.0N" exif:GPSLongitude="0,7.0W"/></x:xmpmeta>')
    xmp.update({NameObject("/Type"): NameObject("/Metadata"), NameObject("/Subtype"): NameObject("/XML")})
    xmp_ref = writer._add_object(xmp)
    image = StreamObject()
    image._data = jpeg
    image.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
                  NameObject("/Width"): NumberObject(32), NameObject("/Height"): NumberObject(32),
                  NameObject("/ColorSpace"): NameObject("/DeviceRGB"), NameObject("/BitsPerComponent"): NumberObject(8),
                  NameObject("/Filter"): NameObject("/DCTDecode"), NameObject("/Metadata"): xmp_ref})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): writer._add_object(image)})})
    content = DecodedStreamObject()
    content.set_data(b"q 200 0 0 200 0 0 cm /Im0 Do Q")
    page[NameObject("/Contents")] = writer._add_object(content)
    page[NameObject("/Annots")] = ArrayObject()
    writer.root_object[NameObject("/Metadata")] = xmp_ref
    writer.add_metadata({"/Title": "Harbour", "/GPSLatitude": "51.5"})
    if encrypt:
        writer.encrypt("secret")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_pdf_clean_copy_drops_xmp_info_and_embedded_jpeg_location(tmp_path):
    from pypdf import PdfReader

    from app.services import filestrip

    data = located_pdf(tmp_path)
    assert b"GPSLatitude" in data and b"Exif" in data
    dest = tmp_path / "clean.pdf"
    filestrip.strip_file({"kind": "document", "lat": 51.5, "name": "plan.pdf"}, data, str(dest))
    clean = dest.read_bytes()
    assert b"GPS" not in clean and b"Exif" not in clean
    reader = PdfReader(io.BytesIO(clean))
    assert len(reader.pages) == 1 and "/Metadata" not in reader.trailer["/Root"] and not reader.metadata
    image = reader.pages[0]["/Resources"]["/XObject"]["/Im0"].get_object()
    assert "/Metadata" not in image and filestrip.raster_located(image._data) is False
    assert Image.open(io.BytesIO(image._data)).size == (32, 32)


def test_plain_pdfs_come_out_whole_and_broken_ones_are_refused(tmp_path):
    from pypdf import PdfReader

    from app.services import filestrip
    from tests.test_documents import pdf_with_text

    plain = pdf_with_text(tmp_path / "plan.pdf", ["Harbour wall", "Second page"]).read_bytes()
    clean = filestrip.clean_member("plan.pdf", plain)
    reader = PdfReader(io.BytesIO(clean))
    assert [page.extract_text() for page in reader.pages] == ["Harbour wall", "Second page"]
    titled = plain.replace(b"/Title (Harbour Plan)", b"/Title (exif:GPSLatitude=\"51,3N\")")
    assert b"GPSLatitude" not in filestrip.clean_member("plan.pdf", titled)
    with pytest.raises(filestrip.LocationRemains):
        filestrip.clean_member("plan.pdf", b"%PDF-1.4\nnot a pdf at all")


def test_encrypted_pdfs_are_refused(tmp_path):
    from app.services import filestrip

    data = located_pdf(tmp_path, encrypt=True)
    dest = tmp_path / "locked.pdf"
    for lat in (None, 51.5):
        with pytest.raises(filestrip.LocationRemains):
            filestrip.strip_file({"kind": "document", "lat": lat, "name": "locked.pdf"}, data, str(dest))
        assert not dest.exists()


def pdf_with(tmp_path, build):
    from pypdf import PdfWriter

    writer = PdfWriter()
    page = writer.add_blank_page(200, 200)
    build(writer, page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def image_xobject(writer, page, data, filt, size=16):
    from pypdf.generic import DictionaryObject, NameObject, NumberObject, StreamObject

    image = StreamObject()
    image._data = data
    image.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
                  NameObject("/Width"): NumberObject(size), NameObject("/Height"): NumberObject(size),
                  NameObject("/ColorSpace"): NameObject("/DeviceRGB"), NameObject("/BitsPerComponent"): NumberObject(8),
                  NameObject("/Filter"): NameObject(filt)})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): writer._add_object(image)})})
    page[NameObject("/Contents")] = stream_of(writer, b"q 16 0 0 16 0 0 cm /Im0 Do Q")


def stream_of(writer, data, **fields):
    from pypdf.generic import DecodedStreamObject, NameObject

    stream = DecodedStreamObject()
    stream.set_data(data)
    for key, value in fields.items():
        stream[NameObject(f"/{key}")] = value
    return writer._add_object(stream)


def located_tiff():
    out = io.BytesIO()
    exif = Image.Exif()
    exif.get_ifd(0x8825).update({1: "N", 2: (51.0, 30.0, 0.0), 3: "W", 4: (0.0, 7.0, 0.0)})
    Image.new("RGB", (4, 4)).save(out, "TIFF", exif=exif)
    return out.getvalue()


def test_pdf_attachments_and_unreached_objects_are_left_out(tmp_path):
    from pypdf import PdfReader
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, TextStringObject

    from app.services import filestrip

    photo = located_jpeg(tmp_path / "photo.jpg").read_bytes()
    tiff = located_tiff()

    def attach(writer, page):
        writer.add_attachment("photo.jpg", photo)
        spec = DictionaryObject({NameObject("/Type"): NameObject("/Filespec"), NameObject("/F"): TextStringObject("p.jpg"),
                                 NameObject("/EF"): DictionaryObject({NameObject("/F"): stream_of(writer, photo)})})
        note = DictionaryObject({NameObject("/Type"): NameObject("/Annot"), NameObject("/Subtype"): NameObject("/FileAttachment"),
                                 NameObject("/Rect"): ArrayObject(), NameObject("/FS"): writer._add_object(spec)})
        page[NameObject("/Annots")] = ArrayObject([writer._add_object(note)])
        page[NameObject("/Extra")] = stream_of(writer, tiff)
        profile = stream_of(writer, b"\x00" * 36 + b"acsp" + tiff, N=NumberObject(3))
        fake = DictionaryObject({NameObject("/FontFile2"): stream_of(writer, tiff)})
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/ColorSpace"): DictionaryObject({NameObject("/CS0"): ArrayObject([NameObject("/ICCBased"), profile])}),
            NameObject("/Properties"): DictionaryObject({NameObject("/P0"): writer._add_object(fake)})})
        page[NameObject("/Contents")] = stream_of(writer, b"/CS0 cs /P0 BDC EMC")
        writer.root_object[NameObject("/OpenAction")] = DictionaryObject({NameObject("/S"): NameObject("/JavaScript"),
                                                                          NameObject("/JS"): TextStringObject("app.alert(1)")})

    clean = filestrip.clean_member("a.pdf", pdf_with(tmp_path, attach))
    reader = PdfReader(io.BytesIO(clean))
    assert reader.attachments == {} and "/Annots" not in reader.pages[0] and "/OpenAction" not in reader.trailer["/Root"]
    for mark in (b"Exif", b"acsp", b"II*", b"EmbeddedFile", b"JavaScript"):
        assert mark not in clean
    assert reader.pages[0]["/Resources"]["/ColorSpace"]["/CS0"] == "/DeviceRGB"


def test_pdf_located_data_reached_through_real_resources_is_refused(tmp_path):
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject

    from app.services import filestrip

    tiff = located_tiff()

    def in_font(writer, page):
        descriptor = DictionaryObject({NameObject("/Type"): NameObject("/FontDescriptor"),
                                       NameObject("/FontFile2"): stream_of(writer, tiff)})
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/TrueType"),
                                 NameObject("/BaseFont"): NameObject("/Spoof"), NameObject("/FontDescriptor"): writer._add_object(descriptor)})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
        page[NameObject("/Contents")] = stream_of(writer, b"BT /F1 12 Tf (a) Tj ET")

    def in_form(writer, page):
        form = stream_of(writer, tiff, Type=NameObject("/XObject"), Subtype=NameObject("/Form"),
                         BBox=ArrayObject([NumberObject(0)] * 4))
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject({NameObject("/Fm0"): form})})
        page[NameObject("/Contents")] = stream_of(writer, b"/Fm0 Do")

    for build in (in_font, in_form):
        with pytest.raises(filestrip.LocationRemains):
            filestrip.clean_member("a.pdf", pdf_with(tmp_path, build))


def test_pdf_images_are_rebuilt_from_their_pixels(tmp_path):
    from pypdf import PdfReader

    from app.services import filestrip

    plain = io.BytesIO()
    Image.new("RGB", (16, 16), (10, 120, 30)).save(plain, "JPEG", progressive=True)
    data = plain.getvalue()
    late = b"\xff\xe1" + struct.pack(">H", 2 + 18) + b"Exif\x00\x00GPSLatitude!" + b"\xff\xfe\x00\x06note"
    scan = data.index(b"\xff\xda")
    second = data.index(b"\xff\xc4", scan) if b"\xff\xc4" in data[scan:] else data.rindex(b"\xff\xd9")
    hidden = data[:second] + late + data[second:] + b"\xff\xd8\xff\xe1trailing"
    coded = io.BytesIO()
    Image.new("RGB", (16, 16), (9, 9, 9)).save(coded, "JPEG2000")
    tagged = coded.getvalue() + struct.pack(">I4s", 8 + 12, b"xml ") + b"<x>tagged</x"
    for raw, filt in ((hidden, "/DCTDecode"), (tagged, "/JPXDecode")):
        source = pdf_with(tmp_path, lambda w, p, d=raw, f=filt: image_xobject(w, p, d, f))
        dest = tmp_path / "i.pdf"
        filestrip.strip_file({"kind": "document", "lat": 51.5, "name": "i.pdf"}, source, str(dest))
        clean = dest.read_bytes()
        dest.unlink()
        for mark in (b"Exif", b"note", b"trailing", b"tagged", b"jP  "):
            assert mark not in clean
        image = PdfReader(io.BytesIO(clean)).pages[0]["/Resources"]["/XObject"]["/Im0"].get_object()
        assert image["/Filter"] == "/DCTDecode" and Image.open(io.BytesIO(image._data)).size == (16, 16)


def raw_image(writer, page, data, size=4):
    from pypdf.generic import DictionaryObject, NameObject, NumberObject

    image = stream_of(writer, data, Type=NameObject("/XObject"), Subtype=NameObject("/Image"), Width=NumberObject(size),
                      Height=NumberObject(size), ColorSpace=NameObject("/DeviceRGB"), BitsPerComponent=NumberObject(8))
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): image})})
    page[NameObject("/Contents")] = stream_of(writer, b"q 4 0 0 4 0 0 cm /Im0 Do Q")


def test_pdf_raw_image_samples_are_checked_and_written_fresh(tmp_path):
    from pypdf import PdfReader

    from app.services import filestrip

    pixels = bytes(range(48))
    clean = filestrip.clean_member("a.pdf", pdf_with(tmp_path, lambda w, p: raw_image(w, p, pixels)))
    image = PdfReader(io.BytesIO(clean)).pages[0]["/Resources"]["/XObject"]["/Im0"].get_object()
    assert image.get_data() == pixels and image["/Filter"] == "/FlateDecode"
    hidden = located_tiff()
    for data in (pixels + hidden, (hidden * 4)[:48], pixels[:47]):
        with pytest.raises(filestrip.LocationRemains):
            filestrip.clean_member("a.pdf", pdf_with(tmp_path, lambda w, p, d=data: raw_image(w, p, d)))


def test_pdf_inline_images_and_unknown_streams_are_refused(tmp_path):
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject

    from app.services import filestrip

    def inline(writer, page):
        page[NameObject("/Contents")] = stream_of(writer, b"q BI /W 1 /H 1 /CS /G /BPC 8 ID \x00 EI Q")

    def sampled(writer, page):
        function = stream_of(writer, b"{ pop 0 }", FunctionType=NumberObject(4), Domain=ArrayObject([NumberObject(0), NumberObject(1)]),
                             Range=ArrayObject([NumberObject(0), NumberObject(1)]))
        shading = DictionaryObject({NameObject("/ShadingType"): NumberObject(2), NameObject("/ColorSpace"): NameObject("/DeviceGray"),
                                    NameObject("/Coords"): ArrayObject([NumberObject(0)] * 4), NameObject("/Function"): function})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Shading"): DictionaryObject({NameObject("/Sh0"): writer._add_object(shading)})})
        page[NameObject("/Contents")] = stream_of(writer, b"/Sh0 sh")

    for build in (inline, sampled):
        with pytest.raises(filestrip.LocationRemains):
            filestrip.clean_member("a.pdf", pdf_with(tmp_path, build))


def test_pdf_dictionaries_keep_only_known_keys(tmp_path):
    from pypdf import PdfReader
    from pypdf.generic import DictionaryObject, NameObject, TextStringObject

    from app.services import filestrip

    def font(writer, page):
        cmap = stream_of(writer, b"begincmap endcmap")
        face = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica"), NameObject("/ToUnicode"): cmap,
                                 NameObject("/Note"): TextStringObject("taken at the harbour")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(face)})})
        page[NameObject("/Contents")] = stream_of(writer, b"BT /F1 12 Tf 10 10 Td (Hi) Tj ET")

    clean = filestrip.clean_member("a.pdf", pdf_with(tmp_path, font))
    face = PdfReader(io.BytesIO(clean)).pages[0]["/Resources"]["/Font"]["/F1"].get_object()
    assert set(face) == {"/Type", "/Subtype", "/BaseFont"} and b"harbour" not in clean


def type3_font(writer, page, glyph):
    from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject

    face = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type3"),
                             NameObject("/FontBBox"): ArrayObject([NumberObject(0)] * 4),
                             NameObject("/FontMatrix"): ArrayObject([NumberObject(1)] * 6),
                             NameObject("/CharProcs"): DictionaryObject({NameObject("/a"): glyph})})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/T3"): writer._add_object(face)})})
    page[NameObject("/Contents")] = stream_of(writer, b"BT /T3 12 Tf (a) Tj ET")


def test_pdf_type3_glyphs_must_be_content_streams(tmp_path):
    from pypdf import PdfReader
    from pypdf.generic import NameObject, NumberObject

    from app.services import filestrip

    good = pdf_with(tmp_path, lambda w, p: type3_font(w, p, stream_of(w, b"0 0 m 1 1 l S")))
    face = PdfReader(io.BytesIO(filestrip.clean_member("a.pdf", good))).pages[0]["/Resources"]["/Font"]["/T3"].get_object()
    assert face["/CharProcs"]["/a"].get_object().get_data() == b"0 0 m 1 1 l S"
    for glyph in (NumberObject(7), NameObject("/Nothing")):
        with pytest.raises(filestrip.LocationRemains):
            filestrip.clean_member("a.pdf", pdf_with(tmp_path, lambda w, p, g=glyph: type3_font(w, p, g)))
    with pytest.raises(filestrip.LocationRemains):
        filestrip.clean_member("a.pdf", pdf_with(tmp_path, lambda w, p: type3_font(w, p, stream_of(w, located_tiff()))))


def indexed_image(writer, page, top, table):
    from pypdf.generic import ArrayObject, ByteStringObject, DictionaryObject, NameObject, NumberObject

    space = ArrayObject([NameObject("/Indexed"), NameObject("/DeviceRGB"), top, ByteStringObject(table)])
    image = stream_of(writer, bytes([0, 1, 1, 0]), Type=NameObject("/XObject"), Subtype=NameObject("/Image"),
                      Width=NumberObject(2), Height=NumberObject(2), ColorSpace=space, BitsPerComponent=NumberObject(8))
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): image})})
    page[NameObject("/Contents")] = stream_of(writer, b"q 2 0 0 2 0 0 cm /Im0 Do Q")


def test_pdf_indexed_colour_tables_are_checked_and_written_fresh(tmp_path):
    from pypdf import PdfReader
    from pypdf.generic import IndirectObject, NumberObject

    from app.services import filestrip

    palette = bytes([255, 0, 0, 0, 0, 255])
    good = pdf_with(tmp_path, lambda w, p: indexed_image(w, p, w._add_object(NumberObject(1)), palette))
    image = PdfReader(io.BytesIO(filestrip.clean_member("a.pdf", good))).pages[0]["/Resources"]["/XObject"]["/Im0"].get_object()
    space = image["/ColorSpace"]
    assert not isinstance(space[2], IndirectObject) and space[2] == 1 and bytes(getattr(space[3], "original_bytes", space[3])) == palette
    for top, table in ((NumberObject(300), palette * 200), (NumberObject(-1), palette), (NumberObject(5), palette)):
        with pytest.raises(filestrip.LocationRemains):
            filestrip.clean_member("a.pdf", pdf_with(tmp_path, lambda w, p, t=top, b=table: indexed_image(w, p, t, b)))


def test_share_refusal_is_remembered(client, tmp_path, monkeypatch):
    from app.services import filestrip, gallerysvc

    src = tmp_path / "src"
    os.makedirs(src)
    (src / "odd.fcad").write_bytes(b"\x00binary project")
    import_dir(client, src)
    media_id = items(client)["odd.fcad"]["id"]
    assert gallerysvc.download_path({"include_location": 0}, media_id) is None
    calls = []
    monkeypatch.setattr(filestrip, "strip_file", lambda *a: calls.append(a))
    assert gallerysvc.download_path({"include_location": 0}, media_id) is None and calls == []


def test_archive_checks_are_bounded(tmp_path):
    import pytest

    from app.services import filestrip, zipsafe

    big = io.BytesIO()
    with zipfile.ZipFile(big, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("notes.txt", "a" * 50000)
    with pytest.raises(filestrip.LocationRemains):
        filestrip._strip_archive(io.BytesIO(big.getvalue()), io.BytesIO(), 0, zipsafe.Budget(member_cap=1000))
    with pytest.raises(filestrip.LocationRemains):
        filestrip._strip_archive(io.BytesIO(big.getvalue()), io.BytesIO(), 0, zipsafe.Budget(total_cap=1000))
    many = io.BytesIO()
    with zipfile.ZipFile(many, "w") as archive:
        for n in range(5):
            archive.writestr(f"n{n}.txt", "x")
    with pytest.raises(filestrip.LocationRemains):
        filestrip._strip_archive(io.BytesIO(many.getvalue()), io.BytesIO(), 0, zipsafe.Budget(max_members=3))
    layer = b"plain"
    name = "deep.txt"
    for depth in range(zipsafe.MAX_DEPTH + 2):
        wrap = io.BytesIO()
        with zipfile.ZipFile(wrap, "w") as archive:
            archive.writestr(name, layer)
        layer, name = wrap.getvalue(), f"level{depth}.zip"
    deep = tmp_path / "deep.formpkg"
    deep.write_bytes(layer)
    with pytest.raises(filestrip.LocationRemains):
        filestrip.strip_file({"kind": "project", "lat": None}, str(deep), str(tmp_path / "deep-out.formpkg"))
