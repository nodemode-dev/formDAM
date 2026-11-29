import io
import json
import os
import zipfile

from PIL import Image

from tests.conftest import HEADERS, import_dir


def pdf_with_text(path, pages):
    objects, kids = [], []
    font_id = 3
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(b"")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for text in pages:
        stream = f"BT /F1 24 Tf 40 700 Td ({text}) Tj ET".encode()
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
        content_id = len(objects)
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_id} 0 R "
                       f"/Resources << /Font << /F1 {font_id} 0 R >> >> >>".encode())
        kids.append(len(objects))
    objects.append(b"<< /Title (Harbour Plan) >>")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{n} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer << /Size {len(objects) + 1} /Root 1 0 R /Info {len(objects)} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(out.getvalue())
    return path


def ooxml(path, parts):
    with zipfile.ZipFile(path, "w") as archive:
        for name, body in parts.items():
            archive.writestr(name, body)
    return path


def docx(path):
    body = ('<w:document><w:body><w:p><w:r><w:t>Tide tables</w:t></w:r></w:p>'
            '<w:p><w:r><w:t xml:space="preserve">for the </w:t></w:r><w:r><w:t>north &amp; south quay</w:t></w:r></w:p></w:body></w:document>')
    return ooxml(path, {"word/document.xml": body, "docProps/core.xml": "<cp:coreProperties><dc:title>Quay notes</dc:title></cp:coreProperties>",
                        "docProps/app.xml": "<Properties><Pages>2</Pages><Words>7</Words></Properties>"})


def pptx(path):
    parts = {f"ppt/slides/slide{n}.xml": f"<p:sld><a:p><a:r><a:t>Slide {n} heading</a:t></a:r></a:p></p:sld>" for n in (1, 2, 3)}
    png = io.BytesIO()
    Image.new("RGB", (40, 30), (0, 0, 220)).save(png, "PNG")
    parts["docProps/thumbnail.png"] = png.getvalue()
    return ooxml(path, parts)


def xlsx(path):
    return ooxml(path, {
        "xl/workbook.xml": '<workbook><sheets><sheet name="Tides" sheetId="1"/><sheet name="Notes" sheetId="2"/></sheets></workbook>',
        "xl/sharedStrings.xml": "<sst><si><t>Port</t></si><si><t>Height</t></si><si><t>Falmouth</t></si></sst>",
        "xl/worksheets/sheet1.xml": ('<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                                     '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>5.2</v></c></row></sheetData></worksheet>'),
    })


def idml(path):
    return ooxml(path, {"designmap.xml": "<Document/>",
                        "Stories/Story_u1.xml": "<Story><Content>Shoreline brochure</Content><Br/><Content>page two text</Content></Story>",
                        "Spreads/Spread_u2.xml": '<Spread><Page Self="a"/><Page Self="b"/></Spread>'})


def docs(client):
    return {i["name"]: i for i in client.get("/api/media", params={"filter": "documents", "limit": 1000}).json()["items"]}


def import_documents(client, tmp_path):
    from app.services import assetwork

    src = tmp_path / "src"
    os.makedirs(src)
    pdf_with_text(src / "plan.pdf", ["Harbour wall", "Second page", "Third page"])
    docx(src / "notes.docx")
    pptx(src / "talk.pptx")
    xlsx(src / "tides.xlsx")
    (src / "ports.csv").write_text("port,height\nFalmouth,5.2\nPlymouth,4.9\n")
    (src / "readme.md").write_text("# Survey\n\nSoundings taken at dawn.\n")
    (src / "log.txt").write_text("Anchor dragged twice\n")
    (src / "memo.rtf").write_text(r"{\rtf1\ansi{\fonttbl{\f0 Arial;}}\f0 Caf\'e9 crew \b bold\b0\par second line}")
    idml(src / "brochure.idml")
    import_dir(client, src)
    assetwork.drain()
    return docs(client)


def test_every_document_type_imports_with_facts_and_text(client, tmp_path):
    found = import_documents(client, tmp_path)
    assert set(found) == {"plan.pdf", "notes.docx", "talk.pptx", "tides.xlsx", "ports.csv", "readme.md", "log.txt", "memo.rtf", "brochure.idml"}
    assert all(item["preview_state"] == 1 for item in found.values()), {n: i["asset"] for n, i in found.items() if i["preview_state"] != 1}
    plan = found["plan.pdf"]
    assert plan["pages"] == 3 and plan["title"] == "Harbour Plan" and plan["subkind"] == "pdf"
    assert found["notes.docx"]["pages"] == 2 and found["notes.docx"]["title"] == "Quay notes"
    assert found["talk.pptx"]["pages"] == 3 and found["tides.xlsx"]["asset"]["sheet_names"] == ["Tides", "Notes"]
    assert found["ports.csv"]["asset"]["rows"] == 3 and found["ports.csv"]["asset"]["columns"] == 2
    assert found["readme.md"]["title"] == "Survey" and found["brochure.idml"]["pages"] == 2
    assert client.get("/api/summary").json()["documents"] == 9
    for word, name in (("harbour wall", "plan.pdf"), ("north & south", "notes.docx"), ("slide 3", "talk.pptx"),
                       ("falmouth", "tides.xlsx"), ("plymouth", "ports.csv"), ("soundings", "readme.md"),
                       ("café crew", "memo.rtf"), ("shoreline", "brochure.idml")):
        spec = {"rules": [{"field": "text", "op": "contains", "value": word}]}
        names = [m["name"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]]
        assert name in names, (word, names)
    thumb = client.get(f"/api/media/{found['talk.pptx']['id']}/thumb", params={"s": 192}).content
    with Image.open(io.BytesIO(thumb)) as img:
        assert img.convert("RGB").getpixel((img.width // 2, img.height // 2))[2] > 180
    spec = {"rules": [{"field": "flag", "value": "document"}, {"field": "pages", "op": ">=", "value": 3}]}
    assert sorted(m["name"] for m in client.get("/api/browse", params={"spec": json.dumps(spec)}).json()["items"]) == ["plan.pdf", "talk.pptx"]


def test_pdf_pages_render_and_protected_pages_stay_off_disk(client, tmp_path):
    from app.services import assetstore

    found = import_documents(client, tmp_path)
    plan = found["plan.pdf"]
    res = client.get(f"/api/media/{plan['id']}/page/1", params={"w": 768})
    assert res.status_code == 200 and os.path.isfile(assetstore.extra_path(plan["id"], "page1_768", "webp"))
    with Image.open(io.BytesIO(res.content)) as img:
        assert max(img.size) == 768
    assert client.get(f"/api/media/{plan['id']}/page/7").status_code == 404
    assert client.get(f"/api/media/{found['notes.docx']['id']}/page/0").status_code == 415
    token = client.post("/api/vault/setup", json={"passkey": "vaultkey9"}, headers=HEADERS).json()["token"]
    assert client.post(f"/api/media/{plan['id']}/hide", headers=HEADERS).status_code == 200
    assert not os.path.exists(assetstore.extra_path(plan["id"], "page1_768", "webp"))
    sealed = client.get(f"/api/media/{plan['id']}/page/2", params={"w": 768}, headers={**HEADERS, "x-dam-vault": token})
    assert sealed.status_code == 200 and sealed.headers["cache-control"] == "no-store"
    assert not os.path.exists(assetstore.extra_path(plan["id"], "page2_768", "webp"))


def test_list_payload_keeps_document_text_short(client, tmp_path):
    from app.services import assetwork

    src = tmp_path / "src"
    os.makedirs(src)
    (src / "long.txt").write_text("word " * 20000)
    import_dir(client, src)
    assetwork.drain()
    item = docs(client)["long.txt"]
    assert len(item["ocr_text"]) <= 2000
    from app.db import q1

    assert len(q1("SELECT ocr_text FROM media WHERE id=?", (item["id"],))["ocr_text"]) > 50000


def test_rtf_text_reader():
    from app.services import docres

    assert docres.rtf_text("{\\rtf1{\\fonttbl{\\f0 Arial;}}\\f0 Hello \\u8364? world\\par next}") == "Hello \u20ac world\nnext"


def test_huge_workbook_parts_preview_quickly(client, tmp_path):
    import time

    from app.services import assetwork, docres

    shared = "<sst>" + "".join(f"<si><t>string {n}</t></si>" for n in range(400000)) + "</sst>"
    sheet = ('<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>3</v></c><c r="B1" t="inlineStr"><is><t>'
             + "W" * 500000 + "</t></is></c></row>"
             + "".join(f'<row r="{n}"><c r="A{n}"><v>{n}</v></c></row>' for n in range(2, 60000)) + "</sheetData></worksheet>")
    src = tmp_path / "src"
    os.makedirs(src)
    ooxml(src / "big.xlsx", {"xl/workbook.xml": '<workbook><sheets><sheet name="Big"/></sheets></workbook>',
                             "xl/sharedStrings.xml": shared, "xl/worksheets/sheet1.xml": sheet})
    started = time.monotonic()
    found = docres.xlsx(str(src / "big.xlsx"), {"name": "big.xlsx"})
    assert time.monotonic() - started < 5
    assert found.preview is not None and found.meta["sheets"] == 1
    cells = docres.sheet_cells(sheet.encode()[: docres.PART_HEAD])
    assert max(r for r, _c, _k, _v in cells) == docres.TABLE_ROWS - 1
    assert docres.shared_strings(shared.encode(), {3}) == ["string 0", "string 1", "string 2", "string 3"]
    bomb = b'<!DOCTYPE x [<!ENTITY a "aaaa">]><sst><si><t>&a;</t></si></sst>'
    assert docres.shared_strings(bomb) == []


def test_xml_with_other_encodings_or_dtds_is_not_read(tmp_path):
    from app.services import docres, imagex, safexml

    entity = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE sst [<!ENTITY a "boom">]><sst><si><t>&a;</t></si></sst>'
    for data in (entity.encode("utf-16"), entity.encode("utf-16-le"), entity.replace("UTF-16", "UTF-8").encode()):
        assert docres.shared_strings(data) == []
    latin = '<?xml version="1.0" encoding="ISO-8859-1"?><sst><si><t>x</t></si></sst>'.encode("latin-1")
    assert docres.shared_strings(latin) == []
    assert docres.shared_strings(b"\xef\xbb\xbf<sst><si><t>ok</t></si></sst>") == ["ok"]
    svg = '<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/hosts">]><svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><text>&x;</text></svg>'
    for data in (svg.encode("utf-16"), svg.encode()):
        assert imagex.sanitise_svg(data) is None
    try:
        safexml.check('<?xml version="1.0" encoding="utf-16"?><a/>'.encode("utf-16"))
        raise AssertionError("UTF-16 XML was read")
    except safexml.UnsafeXml:
        pass
    path = tmp_path / "wide.xlsx"
    ooxml(path, {"xl/workbook.xml": '<workbook><sheets><sheet name="A"/></sheets></workbook>',
                 "xl/sharedStrings.xml": entity.encode("utf-16"),
                 "xl/worksheets/sheet1.xml": '<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c></row></sheetData></worksheet>'})
    found = docres.xlsx(str(path), {"name": "wide.xlsx"})
    assert "boom" not in (found.text or "")


def test_xml_text_is_gathered_once_and_capped():
    import time

    from app.services import safexml

    body = b"<sst><si><t>" + b"a&amp;" * 400000 + b"</t></si></sst>"
    started = time.monotonic()
    ends = [node for event, node in safexml.events(body) if event == "end" and node.tag == "t"]
    assert time.monotonic() - started < 5
    assert len(ends) == 1 and len(ends[0].text) == safexml.TEXT_CAP and ends[0].text.startswith("a&a&")
