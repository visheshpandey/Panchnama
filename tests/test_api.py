"""API tests: the routes the interface depends on."""


def test_page_and_assets_load(client):
    page = client.get("/")
    assert page.status_code == 200 and "Panchnama" in page.text
    assert client.get("/assets/js/app.js").headers["cache-control"] == "no-cache"


def test_ask_is_logged(client):
    r = client.post("/api/ask", json={"question": "How many drives were stolen?"}).json()
    assert r["status"] == "answered" and r["conflicts"]
    log = client.get("/api/audit").json()
    assert log["entries"][0]["action"] == "ASK" and log["verify"]["valid"]


def test_server_paths_are_not_exposed(client):
    assert all("path" not in d for d in client.get("/api/documents").json())
    assert "path" not in client.get("/api/documents/D01").json()
    assert all("path" not in r for r in client.get("/api/integrity").json())


def test_uploaded_record_becomes_searchable(client):
    note = b"Officer note\nA green umbrella was found near Gate 2 on 15/11/2026.\n"
    r = client.post("/api/documents", files={"files": ("officer_note.txt", note, "text/plain")})
    assert r.status_code == 200 and r.json()["stats"]["documents"] == 13
    assert "umbrella" in client.get("/api/search", params={"q": "green umbrella"}).json()[0]["text"]


def test_unsupported_upload_is_refused(client):
    r = client.post("/api/documents", files={"files": ("tool.exe", b"x", "application/octet-stream")})
    assert r.status_code == 400 and "unsupported type" in r.json()["detail"]


def test_brief_includes_pinned_answer(client):
    pin = client.post("/api/ask", json={"question": "How many drives were stolen?"}).json()
    brief = client.post("/api/brief", json={"pins": [pin], "analyst": "Test Analyst"}).text
    for expected in ("PN-2026-117", "Panchnama", "Test Analyst", "How many drives were stolen?", "SHA-256"):
        assert expected in brief


def test_changed_file_is_flagged(client):
    from app import config

    record = config.CASE_DIR / "01_fir_report.txt"
    record.write_text(record.read_text(encoding="utf-8") + "edited", encoding="utf-8")
    changed = [r["doc_id"] for r in client.get("/api/integrity").json() if not r["intact"]]
    assert changed == ["D01"]


def test_read_only_host_uses_a_temporary_folder(tmp_path):
    from app.config import writable_dir

    assert writable_dir(tmp_path / "uploads") == tmp_path / "uploads"
    blocked = tmp_path / "a_file"
    blocked.write_text("not a folder")
    fallback = writable_dir(blocked / "uploads")
    assert fallback.is_dir() and tmp_path not in fallback.parents
