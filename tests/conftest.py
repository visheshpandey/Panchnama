"""Makes the backend importable and gives API tests a throwaway case folder."""
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """The real app, with uploads and the activity log written to a temporary folder."""
    from fastapi.testclient import TestClient

    from app import config, state
    from app.main import app

    uploads = tmp_path / "uploads"
    uploads.mkdir()
    shutil.copytree(config.CASE_DIR, tmp_path / "case_files")
    monkeypatch.setattr(config, "CASE_DIR", tmp_path / "case_files")
    monkeypatch.setattr(config, "UPLOAD_DIR", uploads)
    monkeypatch.setattr(config, "AUDIT_FILE", tmp_path / "audit_log.jsonl")
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    state.get_engine.cache_clear()
    with TestClient(app) as c:
        yield c
    state.get_engine.cache_clear()
