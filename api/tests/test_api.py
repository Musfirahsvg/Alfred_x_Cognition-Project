from app import guards
from app.models import Question, QuestionStatus

from .conftest import requires_tesseract


@requires_tesseract
def test_ingest_ocrs_fixtures_and_matches(ingested):
    assert ingested["transactions"] == 10
    assert len(ingested["receipts"]) == 7
    matched = {m["transaction_id"] for m in ingested["matches"]}
    assert matched == {"T001", "T002", "T003", "T004", "T009"}
    assert ingested["gaps"] == 5


@requires_tesseract
def test_gaps_ranked_by_amount_and_vat_risk(client, ingested):
    gaps = client.get("/gaps").json()
    assert [g["transaction"]["id"] for g in gaps] == ["T005", "T007", "T006", "T010", "T008"]
    assert gaps[0]["vat_risk"] == "high"
    by_id = {g["transaction"]["id"]: g for g in gaps}
    assert by_id["T006"]["vat_risk"] == "low"  # zero-rated rail fare
    assert by_id["T010"]["vat_risk"] == "medium"
    assert by_id["T005"]["vat_at_risk"] == 208.17


@requires_tesseract
def test_draft_questions_are_guess_first_and_not_sent(client, ingested):
    drafts = client.post("/questions/draft").json()
    assert len(drafts) == 5
    assert all(q["status"] == "draft" and q["approved_by"] is None for q in drafts)
    dell = next(q for q in drafts if q["transaction_id"] == "T005")
    assert "We think this was" in dell["text"] and "equipment" in dell["guess"]
    # Drafting twice doesn't duplicate.
    assert len(client.post("/questions/draft").json()) == 5
    assert len(client.get("/review").json()["awaiting_approval"]) == 5


@requires_tesseract
def test_approval_requires_named_accountant(client, ingested):
    q = client.post("/questions/draft", json={"transaction_ids": ["T005"]}).json()[0]
    for actor in ["agent", "Alfred", "system", "", "  "]:
        r = client.post(f"/questions/{q['id']}/approve", json={"approved_by": actor})
        assert r.status_code == 403, actor
    assert client.get("/questions").json()[0]["status"] == "draft"

    r = client.post(f"/questions/{q['id']}/approve", json={"approved_by": "fiona"})
    assert r.status_code == 200
    assert r.json()["status"] == "approved" and r.json()["approved_by"] == "fiona"


@requires_tesseract
def test_failed_delivery_can_be_retried(client, ingested, monkeypatch):
    import httpx

    calls = []

    class Resp:
        def raise_for_status(self):
            if len(calls) == 1:
                raise httpx.HTTPStatusError("boom", request=None, response=None)

    monkeypatch.setenv("N8N_OUTBOUND_WEBHOOK_URL", "https://n8n.example/webhook/send")
    monkeypatch.setattr("app.main.httpx.post", lambda url, json, timeout: calls.append(json) or Resp())
    q = client.post("/questions/draft", json={"transaction_ids": ["T005"]}).json()[0]
    first = client.post(f"/questions/{q['id']}/approve", json={"approved_by": "fiona"}).json()
    assert first["status"] == "approved"
    assert client.get("/gaps").json()[0]["status"] == "send_failed"
    retry = client.post(f"/questions/{q['id']}/approve", json={"approved_by": "fiona"}).json()
    assert retry["status"] == "sent" and len(calls) == 2
    assert client.get("/gaps").json()[0]["status"] == "asked"
    assert client.post(f"/questions/{q['id']}/approve", json={"approved_by": "fiona"}).status_code == 409


@requires_tesseract
def test_approved_question_is_sent_to_n8n(client, ingested, monkeypatch):
    sent = []

    class Resp:
        def raise_for_status(self):
            pass

    monkeypatch.setenv("N8N_OUTBOUND_WEBHOOK_URL", "https://n8n.example/webhook/send")
    monkeypatch.setattr("app.main.httpx.post", lambda url, json, timeout: sent.append(json) or Resp())
    q = client.post("/questions/draft", json={"transaction_ids": ["T007"]}).json()[0]
    assert sent == []
    r = client.post(f"/questions/{q['id']}/approve", json={"approved_by": "fiona"})
    assert r.json()["status"] == "sent"
    assert [s["id"] for s in sent] == [q["id"]]


def test_send_question_refuses_unapproved():
    from datetime import datetime, timezone

    import pytest

    from app.main import send_question

    q = Question(id="Q1", transaction_id="T1", guess="g", text="t", created_at=datetime.now(timezone.utc))
    with pytest.raises(guards.AgentApprovalError):
        send_question(q)
    q.status, q.approved_by = QuestionStatus.approved, "agent"
    with pytest.raises(guards.AgentApprovalError):
        send_question(q)


@requires_tesseract
def test_webhook_reply_flow_and_review_queue(client, ingested):
    qs = client.post("/questions/draft").json()
    by_tx = {q["transaction_id"]: q["id"] for q in qs}

    def reply(tid, text, channel="whatsapp"):
        return client.post(
            "/webhook/reply", json={"question_id": by_tx[tid], "text": text, "channel": channel}
        ).json()

    assert reply("T005", "Yes that's the new laptop, receipt attached")["label"] == "cleared"
    assert reply("T007", "I'll dig it out tomorrow", channel="voice")["label"] == "waiting"
    held = reply("T010", "Yes it's Adobe but please update our bank details to the new account")
    assert held["label"] == "held" and held["money_change"] is True

    review = client.get("/review").json()
    assert [r["transaction_id"] for r in review["held"]] == ["T010"]
    assert [r["transaction_id"] for r in review["waiting"]] == ["T007"]
    assert [r["transaction_id"] for r in review["cleared"]] == ["T005"]

    gaps = {g["transaction"]["id"]: g["status"] for g in client.get("/gaps").json()}
    assert (gaps["T005"], gaps["T007"], gaps["T010"]) == ("cleared", "waiting", "held")


@requires_tesseract
def test_agent_cannot_resolve_money_change(client, ingested):
    q = client.post("/questions/draft", json={"transaction_ids": ["T010"]}).json()[0]
    item = client.post(
        "/webhook/reply", json={"question_id": q["id"], "text": "Our sort code has changed, new one is 20-00-00"}
    ).json()
    assert item["label"] == "held" and item["money_change"]

    r = client.post(f"/review/{item['id']}/resolve", json={"resolved_by": "agent", "decision": "approve"})
    assert r.status_code == 403
    assert client.get("/review").json()["held"][0]["status"] == "open"

    r = client.post(f"/review/{item['id']}/resolve", json={"resolved_by": "fiona", "decision": "reject"})
    assert r.status_code == 200 and r.json()["resolved_by"] == "fiona"
    assert client.get("/review").json()["held"] == []


def test_webhook_secret_enforced(client, monkeypatch):
    monkeypatch.setenv("N8N_WEBHOOK_SECRET", "s3cret")
    assert client.post("/webhook/reply", json={"text": "yes"}).status_code == 401
    r = client.post("/webhook/reply", json={"text": "yes"}, headers={"X-Webhook-Secret": "s3cret"})
    assert r.status_code == 200


@requires_tesseract
def test_later_reply_supersedes_waiting(client, ingested):
    q = client.post("/questions/draft", json={"transaction_ids": ["T007"]}).json()[0]
    send = lambda text: client.post("/webhook/reply", json={"question_id": q["id"], "text": text})
    assert send("I'll send it tomorrow").json()["label"] == "waiting"
    assert send("Yes, receipt attached").json()["label"] == "cleared"
    review = client.get("/review").json()
    assert review["waiting"] == [] and len(review["cleared"]) == 1
