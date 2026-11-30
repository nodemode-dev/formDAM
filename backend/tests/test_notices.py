from tests.conftest import HEADERS


def test_engine_serves_the_bundled_third_party_notices(client):
    res = client.get("/api/notices", headers=HEADERS)
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/plain")
    for line in ("python: pypdf 7.2.0", "npm: lottie-web 5.12.2", "crate: tauri ", "binary: ffmpeg "):
        assert line in res.text


def test_missing_notices_are_reported_not_invented(client, tmp_path, monkeypatch):
    from app.routers import system

    monkeypatch.setattr(system, "notices_path", lambda: str(tmp_path / "none.txt"))
    assert client.get("/api/notices", headers=HEADERS).status_code == 404
