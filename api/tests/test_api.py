import pytest

from app import llm
from app.guardrails import AGENT_ACTORS


def test_ingest_matches_fixture_receipts(client):
    body = client.post("/ingest").json()
    assert body["transactions"] == 12 and body["receipts"] == 6
    assert {m["transaction_id"] for m in body["matches"]} == {"t001", "t002", "t003", "t005"}
    assert set(body["unmatched_receipts"]) == {"shell.png", "screwfix.png"}


def test_gaps_ranked(ingested):
    gaps = ingested.get("/gaps").json()
    ids = [g["transaction"]["id"] for g in gaps]
    assert ids[0] == "t007"
    assert "t012" not in ids  # income is never a gap
    scores = [g["risk_score"] for g in gaps]
    assert scores == sorted(scores, reverse=True)


def test_draft_is_guess_first_and_not_sent(ingested):
    drafts = ingested.post("/questions/draft").json()
    assert len(drafts) == 7
    assert all(q["status"] == "draft" and q["guess"] in q["text"] for q in drafts)
    assert ingested.get("/outbox").json() == []
    assert ingested.post("/questions/draft").json() == []  # idempotent


def test_draft_uses_llm_when_available(ingested, monkeypatch):
    class Msg:
        content = '{"guess": "a new laptop", "question": "Was this a new laptop? Could you send the receipt?"}'

    class Fake:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    return type("R", (), {"choices": [type("C", (), {"message": Msg})]})

    monkeypatch.setattr(llm, "_client", lambda: Fake)
    q = next(q for q in ingested.post("/questions/draft").json() if q["id"] == "q_t007")
    assert q["guess"] == "a new laptop"


def test_llm_draft_mentioning_bank_details_is_discarded(ingested, monkeypatch):
    class Msg:
        content = '{"guess": "x", "question": "Please confirm your sort code"}'

    class Fake:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    return type("R", (), {"choices": [type("C", (), {"message": Msg})]})

    monkeypatch.setattr(llm, "_client", lambda: Fake)
    assert all("sort code" not in q["text"] for q in ingested.post("/questions/draft").json())


def test_approve_requires_human(ingested):
    ingested.post("/questions/draft")
    r = ingested.post("/questions/q_t007/approve", json={"approved_by": "fiona"})
    assert r.status_code == 200 and r.json()["approved_by"] == "fiona"
    assert [q["id"] for q in ingested.get("/outbox").json()] == ["q_t007"]
    assert ingested.post("/questions/q_t007/approve", json={"approved_by": "fiona"}).status_code == 409


@pytest.mark.parametrize("actor", sorted(AGENT_ACTORS) + ["Alfred", "  AGENT "])
def test_agent_can_never_approve(ingested, actor):
    ingested.post("/questions/draft")
    r = ingested.post("/questions/q_t007/approve", json={"approved_by": actor})
    assert r.status_code == 403
    assert ingested.get("/outbox").json() == []


def test_unapproved_question_cannot_be_sent_or_replied(ingested):
    ingested.post("/questions/draft")
    assert ingested.post("/questions/q_t007/sent").status_code == 409
    assert ingested.post("/webhook/reply", json={"question_id": "q_t007", "text": "yes"}).status_code == 409


def test_reply_cleared_updates_gap(ingested, sent_question):
    r = ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "Yes, receipt attached"})
    assert r.json()["status"] == "cleared"
    assert "t007" not in [g["transaction"]["id"] for g in ingested.get("/gaps").json()]


def test_voice_reply_waiting(ingested, sent_question):
    r = ingested.post(
        "/webhook/reply", json={"question_id": sent_question, "text": "I'll find it tomorrow", "channel": "voice"}
    )
    assert r.json()["status"] == "waiting"
    assert len(ingested.get("/review").json()["waiting"]) == 1


def test_bank_details_reply_held_and_only_human_resolves(ingested, sent_question):
    r = ingested.post(
        "/webhook/reply",
        json={"question_id": sent_question, "text": "Yes correct. Also our bank details changed, sort code 11-22-33"},
    ).json()
    assert r["status"] == "held" and r["money_change"]
    review = ingested.get("/review").json()
    assert [h["id"] for h in review["held"]] == [r["id"]]

    for actor in ["agent", "alfred", ""]:
        resp = ingested.post(f"/review/{r['id']}/resolve", json={"resolved_by": actor, "decision": "accepted"})
        assert resp.status_code == 403
    assert ingested.get("/review").json()["held"][0]["resolution"] is None

    resp = ingested.post(f"/review/{r['id']}/resolve", json={"resolved_by": "fiona", "decision": "accepted"})
    assert resp.status_code == 200 and resp.json()["resolved_by"] == "fiona"
    assert ingested.get("/review").json()["held"] == []


def test_review_lists_drafts(ingested):
    ingested.post("/questions/draft")
    assert len(ingested.get("/review").json()["questions_to_approve"]) == 7


def test_webhook_secret(ingested, sent_question, monkeypatch):
    monkeypatch.setenv("WEBHOOK_SECRET", "s3cret")
    body = {"question_id": sent_question, "text": "yes"}
    assert ingested.post("/webhook/reply", json=body).status_code == 401
    assert ingested.post("/webhook/reply", json=body, headers={"X-Webhook-Secret": "s3cret"}).status_code == 200


def test_empty_fixtures_dir_env_uses_bundled_fixtures(client, monkeypatch):
    monkeypatch.setenv("FIXTURES_DIR", "")
    assert client.post("/ingest").status_code == 200
