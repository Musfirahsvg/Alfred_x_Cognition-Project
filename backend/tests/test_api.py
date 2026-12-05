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


def test_fixture_sidecars_work_without_ocr(client, monkeypatch):
    from app import ocr

    def missing_engine(*_args):
        raise FileNotFoundError("tesseract")

    monkeypatch.setattr(ocr, "_ocr_cached", missing_engine)
    test_ingest_matches_fixture_receipts(client)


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
    q = next(q for q in ingested.post("/questions/draft").json() if q["transaction_id"] == "t007")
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


def test_approve_requires_human(ingested, draft_question):
    url = f"/questions/{draft_question}/approve"
    r = ingested.post(url, json={"approved_by": "fiona"})
    assert r.status_code == 200 and r.json()["approved_by"] == "fiona"
    assert [q["id"] for q in ingested.get("/outbox").json()] == [draft_question]
    assert ingested.post(url, json={"approved_by": "fiona"}).status_code == 409


@pytest.mark.parametrize("actor", sorted(AGENT_ACTORS) + ["Alfred", "  AGENT "])
def test_agent_can_never_approve(ingested, draft_question, actor):
    r = ingested.post(f"/questions/{draft_question}/approve", json={"approved_by": actor})
    assert r.status_code == 403
    assert ingested.get("/outbox").json() == []


def test_unapproved_question_cannot_be_sent_or_replied(ingested, draft_question):
    assert ingested.post(f"/questions/{draft_question}/sent").status_code == 409
    assert ingested.post("/webhook/reply", json={"question_id": draft_question, "text": "yes"}).status_code == 409


def test_reingest_invalidates_previous_question_and_review_ids(ingested, sent_question):
    old_reply = ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "Use the new IBAN"}).json()
    ingested.post("/ingest").raise_for_status()
    qid = next(q["id"] for q in ingested.post("/questions/draft").json() if q["transaction_id"] == "t007")
    ingested.post(f"/questions/{qid}/approve", json={"approved_by": "Tom"}).raise_for_status()
    new_reply = ingested.post("/webhook/reply", json={"question_id": qid, "text": "Use the new IBAN"}).json()
    assert qid != sent_question and new_reply["id"] != old_reply["id"]
    assert ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "yes"}).status_code == 404
    assert ingested.post(
        f"/review/{old_reply['id']}/resolve", json={"resolved_by": "Fiona", "decision": "accepted"}
    ).status_code == 404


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


@pytest.mark.parametrize("accept_first", [True, False])
@pytest.mark.parametrize("accept_latest, expected", [(True, "cleared"), (False, "open")])
def test_resolving_held_replies_is_independent_of_review_order(
    ingested, sent_question, accept_first, accept_latest, expected
):
    payload = {"question_id": sent_question}
    early = ingested.post("/webhook/reply", json={**payload, "text": "Update the sort code"}).json()
    receipt = ingested.post("/webhook/reply", json={**payload, "text": "Yes, receipt attached"}).json()
    accepted, rejected = (receipt, early) if accept_latest else (early, receipt)
    decisions = [(accepted, "accepted"), (rejected, "rejected")]
    if not accept_first:
        decisions.reverse()

    def resolve(item, decision):
        ingested.post(
            f"/review/{item['id']}/resolve", json={"resolved_by": "Fiona", "decision": decision}
        ).raise_for_status()

    resolve(*decisions[0])
    assert any(g["transaction"]["id"] == "t007" for g in ingested.get("/gaps").json())
    resolve(*decisions[1])
    gaps = ingested.get("/gaps", params={"include_cleared": True}).json()
    assert next(g["status"] for g in gaps if g["transaction"]["id"] == "t007") == expected


def test_a_confirmation_cannot_bypass_unresolved_scam_flag(ingested, sent_question):
    ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "Use our new bank account"})
    reply = ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "Yes, receipt attached"})
    assert reply.json()["status"] == "held"
    assert not ingested.get("/review").json()["cleared"]


def test_webhook_secret(ingested, sent_question, monkeypatch):
    monkeypatch.setenv("WEBHOOK_SECRET", "s3cret")
    body = {"question_id": sent_question, "text": "yes"}
    assert ingested.post("/webhook/reply", json=body).status_code == 401
    assert ingested.post("/webhook/reply", json=body, headers={"X-Webhook-Secret": "s3cret"}).status_code == 200


def test_empty_fixtures_dir_env_uses_bundled_fixtures(client, monkeypatch):
    monkeypatch.setenv("FIXTURES_DIR", "")
    assert client.post("/ingest").status_code == 200


ACCOUNTANT_ROUTES = [
    ("post", "/ingest"),
    ("get", "/gaps"),
    ("post", "/questions/draft"),
    ("get", "/questions"),
    ("post", "/questions/q_t007/approve"),
    ("get", "/review"),
    ("post", "/review/r_0001/resolve"),
]


@pytest.mark.parametrize("method, path", ACCOUNTANT_ROUTES)
def test_accountant_routes_require_api_key(client, monkeypatch, method, path):
    monkeypatch.setenv("ACCOUNTANT_API_KEY", "k")
    assert getattr(client, method)(path).status_code == 401
    assert getattr(client, method)(path, headers={"X-API-Key": "wrong"}).status_code == 401


def test_api_key_allows_full_flow(client, monkeypatch):
    monkeypatch.setenv("ACCOUNTANT_API_KEY", "k")
    monkeypatch.setenv("WEBHOOK_SECRET", "s")
    h = {"X-API-Key": "k"}
    assert client.post("/ingest", headers=h).status_code == 200
    drafts = client.post("/questions/draft", headers=h).json()
    qid = next(q["id"] for q in drafts if q["transaction_id"] == "t007")
    assert client.post(f"/questions/{qid}/approve", json={"approved_by": "fiona"}, headers=h).status_code == 200
    assert client.get("/outbox").status_code == 401
    assert client.get("/outbox", headers=h).status_code == 401  # outbox is for n8n only
    assert len(client.get("/outbox", headers={"X-Webhook-Secret": "s"}).json()) == 1
    body = {"question_id": qid, "text": "yes, attached"}
    assert client.post("/webhook/reply", json=body).status_code == 401
    assert client.post("/webhook/reply", json=body, headers=h).status_code == 200  # accountant logs a reply


def test_follow_up_question_after_rejection(ingested, sent_question):
    r = ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "hmm"}).json()
    assert r["status"] == "held"
    assert ingested.post("/questions/draft").json() == []  # no new drafts while gaps are held
    ingested.post(f"/review/{r['id']}/resolve", json={"resolved_by": "fiona", "decision": "rejected"})
    follow_up = ingested.post("/questions/draft").json()
    assert [q["transaction_id"] for q in follow_up] == ["t007"]
    assert follow_up[0]["id"] != sent_question


def test_follow_up_reply_after_waiting_supersedes_it(ingested, sent_question):
    ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "I'll send it tomorrow"})
    r = ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "Yes, receipt attached"})
    assert r.json()["status"] == "cleared"
    review = ingested.get("/review").json()
    assert review["waiting"] == [] and len(review["cleared"]) == 1


@pytest.mark.parametrize("approved_before_clearance", [True, False])
def test_cleared_gap_cannot_send_a_follow_up(ingested, sent_question, approved_before_clearance):
    held = ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "Not ours"}).json()
    ingested.post(
        f"/review/{held['id']}/resolve", json={"resolved_by": "Fiona", "decision": "rejected"}
    ).raise_for_status()
    follow_up = ingested.post("/questions/draft").json()[0]["id"]
    approve_url = f"/questions/{follow_up}/approve"
    if approved_before_clearance:
        ingested.post(approve_url, json={"approved_by": "Tom"}).raise_for_status()
        assert [q["id"] for q in ingested.get("/outbox").json()] == [follow_up]
    else:
        queued_drafts = {q["id"] for q in ingested.get("/review").json()["questions_to_approve"]}
        assert follow_up in queued_drafts
    ingested.post("/webhook/reply", json={"question_id": sent_question, "text": "Yes, receipt attached"}).raise_for_status()
    if not approved_before_clearance:
        assert ingested.post(approve_url, json={"approved_by": "Tom"}).status_code == 409
        assert {q["id"] for q in ingested.get("/review").json()["questions_to_approve"]} == queued_drafts - {follow_up}
    assert ingested.get("/outbox").json() == []
    assert ingested.post(f"/questions/{follow_up}/sent").status_code == 409
