import shutil

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import store

requires_tesseract = pytest.mark.skipif(
    shutil.which("tesseract") is None, reason="tesseract binary not installed"
)


@pytest.fixture(autouse=True)
def no_llm(monkeypatch):
    for var in ("OPENAI_API_KEY", "N8N_OUTBOUND_WEBHOOK_URL", "N8N_WEBHOOK_SECRET"):
        monkeypatch.delenv(var, raising=False)
    store.reset()
    yield
    store.reset()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def ingested(client):
    r = client.post("/ingest")
    assert r.status_code == 200
    return r.json()
