import logging
import threading
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import config, guards, llm
from .classify import classify_reply
from .gaps import rank_gaps
from .matching import load_transactions, match
from .models import (
    ApproveIn,
    DraftIn,
    Question,
    QuestionStatus,
    ReplyClass,
    ReplyIn,
    ResolveIn,
    ReviewItem,
)
from .ocr import load_receipts
from .store import store

log = logging.getLogger(__name__)
_approve_lock = threading.Lock()

app = FastAPI(title="Alfred reconciliation API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/ingest")
def ingest():
    fixtures = config.fixtures_dir()
    store.reset()
    for t in load_transactions(fixtures / "transactions.csv"):
        store.transactions[t.id] = t
    for r in load_receipts(fixtures / "receipts"):
        store.receipts[r.id] = r
    store.matches = match(list(store.transactions.values()), list(store.receipts.values()))
    matched = {m.transaction_id for m in store.matches}
    unmatched = [t for t in store.transactions.values() if t.id not in matched]
    store.gaps = {g.transaction.id: g for g in rank_gaps(unmatched)}
    return {
        "transactions": len(store.transactions),
        "receipts": [r.model_dump(exclude={"raw_text"}) for r in store.receipts.values()],
        "matches": [m.model_dump() for m in store.matches],
        "gaps": len(store.gaps),
    }


@app.get("/gaps")
def get_gaps():
    return [g.model_dump() for g in store.gaps.values()]


@app.post("/questions/draft")
def draft_questions(body: DraftIn | None = None):
    ids = body.transaction_ids if body and body.transaction_ids else list(store.gaps)
    drafted = []
    for tid in ids:
        gap = store.gaps.get(tid)
        if gap is None:
            raise HTTPException(404, f"no gap for transaction {tid}")
        if gap.question_id:
            drafted.append(store.questions[gap.question_id])
            continue
        guess, text = llm.draft_question(gap.transaction)
        q = Question(
            id=store.next_id("Q", store.questions),
            transaction_id=tid,
            guess=guess,
            text=text,
            created_at=_now(),
        )
        store.questions[q.id] = q
        gap.question_id = q.id
        gap.status = "drafted"
        drafted.append(q)
    return [q.model_dump() for q in drafted]


@app.get("/questions")
def list_questions(status: QuestionStatus | None = None):
    return [q.model_dump() for q in store.questions.values() if status is None or q.status == status]


def send_question(q: Question) -> bool:
    """Hand an approved question to n8n. Refuses anything not approved by a human."""
    if q.status != QuestionStatus.approved or guards.is_agent(q.approved_by):
        raise guards.AgentApprovalError(f"question {q.id} has not been approved by an accountant")
    url = config.n8n_outbound_webhook_url()
    if not url:
        return False
    httpx.post(url, json=q.model_dump(mode="json"), timeout=10).raise_for_status()
    return True


@app.post("/questions/{question_id}/approve")
def approve_question(question_id: str, body: ApproveIn):
    q = store.questions.get(question_id)
    if q is None:
        raise HTTPException(404, "question not found")
    approver = guards.http_require_human(body.approved_by, "approving a question")
    with _approve_lock:
        return _approve_and_send(q, approver)


def _approve_and_send(q: Question, approver: str) -> dict:
    if q.status == QuestionStatus.sent:
        raise HTTPException(409, "question is already sent")
    if q.status == QuestionStatus.draft:
        q.status = QuestionStatus.approved
        q.approved_by = approver
        q.approved_at = _now()
    gap_status = "asked"
    try:
        if send_question(q):
            q.status = QuestionStatus.sent
            q.sent_at = _now()
    except httpx.HTTPError:
        log.exception("n8n outbound webhook failed; approve again to retry")
        gap_status = "send_failed"
    if (gap := store.gaps.get(q.transaction_id)) is not None:
        gap.status = gap_status
    return q.model_dump()


@app.post("/webhook/reply")
def webhook_reply(body: ReplyIn, x_webhook_secret: str | None = Header(default=None)):
    secret = config.n8n_webhook_secret()
    if secret and x_webhook_secret != secret:
        raise HTTPException(401, "bad webhook secret")

    q = store.questions.get(body.question_id) if body.question_id else None
    tid = body.transaction_id or (q.transaction_id if q else None)
    result = classify_reply(body.text)
    item = ReviewItem(
        id=store.next_id("RP", store.replies),
        question_id=body.question_id,
        transaction_id=tid,
        channel=body.channel,
        text=body.text,
        label=result.label,
        reason=result.reason,
        money_change=result.money_change,
        received_at=_now(),
    )
    if item.label == ReplyClass.cleared:
        item.status = "resolved"
        item.resolved_by = "agent"
        item.decision = "cleared"
    if tid:
        for prev in store.replies.values():
            if prev.transaction_id == tid and prev.status == "open" and prev.label == ReplyClass.waiting:
                prev.status = "superseded"
    store.replies[item.id] = item
    if tid and (gap := store.gaps.get(tid)) is not None:
        gap.status = item.label.value
    return item.model_dump()


@app.get("/review")
def review_queue():
    open_items = [r for r in store.replies.values() if r.status == "open"]
    return {
        "awaiting_approval": [
            q.model_dump() for q in store.questions.values() if q.status == QuestionStatus.draft
        ],
        "held": [r.model_dump() for r in open_items if r.label == ReplyClass.held],
        "waiting": [r.model_dump() for r in open_items if r.label == ReplyClass.waiting],
        "cleared": [r.model_dump() for r in store.replies.values() if r.label == ReplyClass.cleared],
    }


@app.post("/review/{item_id}/resolve")
def resolve_review(item_id: str, body: ResolveIn):
    item = store.replies.get(item_id)
    if item is None:
        raise HTTPException(404, "review item not found")
    action = "approving a money change" if item.money_change else "resolving a held reply"
    item.resolved_by = guards.http_require_human(body.resolved_by, action)
    item.decision = body.decision
    item.status = "resolved"
    if item.transaction_id and (gap := store.gaps.get(item.transaction_id)) is not None:
        gap.status = "cleared" if body.decision == "approve" else "held"
    return item.model_dump()
