import io
import os

import pytest

from tests.conftest import HEADERS, import_dir, wait_job
from tests.test_formats_extra import pdf_with, stream_of


def refused_pdf(tmp_path):
    from pypdf.generic import NameObject

    def build(writer, page):
        page[NameObject("/Contents")] = stream_of(writer, b"0 0 1 rg 20 20 160 160 re f q BI /W 1 /H 1 /CS /G /BPC 8 ID \x00 EI Q")

    return pdf_with(tmp_path, build)


def test_a_pdf_the_rebuild_refuses_can_be_flattened_on_request(tmp_path):
    from pypdf import PdfReader

    from app.services import filestrip

    data = refused_pdf(tmp_path)
    dest = tmp_path / "flat.pdf"
    with pytest.raises(filestrip.FlattenAvailable):
        filestrip.strip_file({"kind": "document", "lat": 51.5, "name": "plan.pdf"}, data, str(dest))
    assert not dest.exists()
    filestrip.strip_file({"kind": "document", "lat": 51.5, "name": "plan.pdf"}, data, str(dest), flatten=True)
    reader = PdfReader(io.BytesIO(dest.read_bytes()))
    page = reader.pages[0]
    image = page["/Resources"]["/XObject"]["/Im0"].get_object()
    assert len(reader.pages) == 1 and "/Info" not in reader.trailer and image["/Filter"] == "/DCTDecode"
    assert page.extract_text() == "" and image["/Width"] > 300


def test_encrypted_and_archived_pdfs_are_never_offered_flattening(tmp_path):
    import zipfile

    from app.services import filestrip
    from tests.test_formats_extra import located_pdf

    with pytest.raises(filestrip.LocationRemains) as refused:
        filestrip.strip_file({"kind": "document", "lat": None, "name": "l.pdf"}, located_pdf(tmp_path, encrypt=True),
                             str(tmp_path / "l.pdf"), flatten=True)
    assert not isinstance(refused.value, filestrip.FlattenAvailable)
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w") as archive:
        archive.writestr("inside.pdf", refused_pdf(tmp_path))
    with pytest.raises(filestrip.LocationRemains) as zipped:
        filestrip.strip_file({"kind": "resource", "lat": None, "name": "b.zip"}, bundle.getvalue(), str(tmp_path / "b.zip"))
    assert not isinstance(zipped.value, filestrip.FlattenAvailable)


def test_export_lists_flattenable_pdfs_and_flattens_only_when_asked(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    (src / "plan.pdf").write_bytes(refused_pdf(tmp_path))
    import_dir(client, src)
    item = client.get("/api/media", params={"filter": "all"}).json()["items"][0]
    out = tmp_path / "out"
    body = {"ids": [item["id"]], "dest": str(out), "options": {"original": True, "location": False}}
    first = wait_job(client, client.post("/api/export", json=body, headers=HEADERS).json()["job_id"])
    assert first["counts"]["exported"] == 0 and first["flattenable"] == [{"id": item["id"], "name": "plan.pdf"}]
    assert not (out / "plan.pdf").exists()
    body["options"]["flatten_pdfs"] = True
    second = wait_job(client, client.post("/api/export", json=body, headers=HEADERS).json()["job_id"])
    assert second["counts"]["exported"] == 1 and "flattenable" not in second
    assert (out / "plan.pdf").read_bytes().startswith(b"%PDF-")


def test_packages_stop_and_name_pdfs_that_need_flattening(client, tmp_path):
    src = tmp_path / "src"
    os.makedirs(src)
    (src / "plan.pdf").write_bytes(refused_pdf(tmp_path))
    import_dir(client, src)
    item = client.get("/api/media", params={"filter": "all"}).json()["items"][0]
    body = {"ids": [item["id"]], "password": "a-long-enough-password", "dest": str(tmp_path / "pkg"), "include_location": False}
    refused = wait_job(client, client.post("/api/packages", json=body, headers=HEADERS).json()["job_id"])
    assert refused["phase"] == "error" and refused["flattenable"][0]["id"] == item["id"]
    made = wait_job(client, client.post("/api/packages", json={**body, "flatten_pdfs": True}, headers=HEADERS).json()["job_id"])
    assert made["phase"] == "done" and os.path.isfile(made["path"])
