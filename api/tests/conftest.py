import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.store import store


@pytest.fixture(autouse=True)
def _no_llm(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("WEBHOOK_SECRET", raising=False)
    monkeypatch.delenv("ACCOUNTANT_API_KEY", raising=False)
    store.reset()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def ingested(client):
    assert client.post("/ingest").status_code == 200
    return client


@pytest.fixture
def sent_question(ingested):
    """A drafted, approved and sent question for the Apple Store gap (t007)."""
    ingested.post("/questions/draft")
    ingested.post("/questions/q_t007/approve", json={"approved_by": "fiona"})
    ingested.post("/questions/q_t007/sent")
    return "q_t007"
