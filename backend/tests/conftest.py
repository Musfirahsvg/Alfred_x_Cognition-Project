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
def draft_question(ingested):
    return next(q["id"] for q in ingested.post("/questions/draft").json() if q["transaction_id"] == "t007")


@pytest.fixture
def sent_question(ingested, draft_question):
    """A drafted, approved and sent question for the Apple Store gap (t007)."""
    ingested.post(f"/questions/{draft_question}/approve", json={"approved_by": "fiona"})
    ingested.post(f"/questions/{draft_question}/sent")
    return draft_question
