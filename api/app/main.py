import hmac

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .classify import classify_reply
from .gaps import rank_gaps
from .guardrails import AgentApprovalError, require_human
from .llm import draft_question
from .matching import load_transactions, match_receipts
from .models import ApproveRequest, Question, Reply, ReplyWebhook, ResolveRequest
from .ocr import load_receipts
from .store import store

app = FastAPI(title="Alfred API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)

GAP_STATUS = {"cleared": "cleared", "waiting": "waiting", "held": "held"}


def verify_webhook(x_webhook_secret: str | None = Header(default=None)) -> None:
    secret = config.webhook_secret()
    if secret and not hmac.compare_digest(x_webhook_secret or "", secret):
        raise HTTPException(401, "Invalid webhook secret")


def _human(actor: str, action: str) -> str:
    try:
        return require_human(actor, action)
    except AgentApprovalError as exc:
        raise HTTPException(403, str(exc)) from exc


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/ingest")
def ingest():
    root = config.fixtures_dir()
    csv_path = root / "transactions.csv"
    if not csv_path.exists():
        raise HTTPException(404, f"{csv_path} not found")
    transactions = load_transactions(csv_path)
    receipts = load_receipts(root / "receipts")
    matches = match_receipts(transactions, receipts)
    matched_ids = {m.transaction_id for m in matches}
    unmatched = [t for t in transactions if t.amount < 0 and t.id not in matched_ids]
    with store.lock:
        store.reset()
        store.transactions = {t.id: t for t in transactions}
        store.receipts = receipts
        store.matches = matches
        store.gaps = {g.transaction.id: g for g in rank_gaps(unmatched)}
    return {
        "transactions": len(transactions),
        "receipts": len(receipts),
        "matched": len(matches),
        "gaps": len(unmatched),
        "matches": matches,
        "unmatched_receipts": [r.file for r in receipts if r.file not in {m.receipt_file for m in matches}],
    }


@app.get("/gaps")
def gaps(include_cleared: bool = False):
    return [g for g in store.gaps.values() if include_cleared or g.status != "cleared"]


@app.post("/questions/draft")
def draft_questions():
    drafted = []
    with store.lock:
        for gap in store.gaps.values():
            qid = f"q_{gap.transaction.id}"
            if gap.status != "open" or qid in store.questions:
                continue
            draft = draft_question(gap)
            q = Question(id=qid, transaction_id=gap.transaction.id, guess=draft["guess"], text=draft["question"])
            store.questions[qid] = q
            drafted.append(q)
    return drafted


@app.get("/questions")
def list_questions(status: str | None = None):
    return [q for q in store.questions.values() if status is None or q.status == status]


def _question(qid: str) -> Question:
    q = store.questions.get(qid)
    if q is None:
        raise HTTPException(404, f"Question {qid} not found")
    return q


@app.post("/questions/{qid}/approve")
def approve_question(qid: str, body: ApproveRequest):
    approver = _human(body.approved_by, "Approving a client question")
    with store.lock:
        q = _question(qid)
        if q.status != "draft":
            raise HTTPException(409, f"Question {qid} is already {q.status}")
        q.status, q.approved_by = "approved", approver
        store.gaps[q.transaction_id].status = "asked"
    return q


@app.get("/outbox")
def outbox():
    """Approved questions n8n may send. Drafts never appear here."""
    return [q for q in store.questions.values() if q.status == "approved"]


@app.post("/questions/{qid}/sent", dependencies=[Depends(verify_webhook)])
def mark_sent(qid: str):
    with store.lock:
        q = _question(qid)
        if q.status != "approved":
            raise HTTPException(409, f"Question {qid} is {q.status}; only approved questions can be sent")
        q.status = "sent"
    return q


@app.post("/webhook/reply", dependencies=[Depends(verify_webhook)])
def webhook_reply(body: ReplyWebhook):
    with store.lock:
        q = _question(body.question_id)
        if q.status not in {"approved", "sent", "answered"}:
            raise HTTPException(409, f"Question {q.id} was never approved; refusing reply")
        status, reason, money_change = classify_reply(body.text)
        reply = Reply(
            id=f"r_{len(store.replies) + 1:04d}",
            question_id=q.id,
            transaction_id=q.transaction_id,
            text=body.text,
            channel=body.channel,
            status=status,
            reason=reason,
            money_change=money_change,
        )
        store.replies[reply.id] = reply
        q.status = "answered"
        store.gaps[q.transaction_id].status = GAP_STATUS[status]
    return reply


@app.get("/review")
def review():
    """Fiona's queue: drafts awaiting approval and replies needing a human."""
    return {
        "questions_to_approve": [q for q in store.questions.values() if q.status == "draft"],
        "held": [r for r in store.replies.values() if r.status == "held" and r.resolution is None],
        "waiting": [r for r in store.replies.values() if r.status == "waiting"],
        "cleared": [r for r in store.replies.values() if r.status == "cleared"],
    }


@app.post("/review/{reply_id}/resolve")
def resolve(reply_id: str, body: ResolveRequest):
    resolver = _human(body.resolved_by, "Resolving a held reply")
    with store.lock:
        reply = store.replies.get(reply_id)
        if reply is None:
            raise HTTPException(404, f"Reply {reply_id} not found")
        if reply.status != "held" or reply.resolution is not None:
            raise HTTPException(409, f"Reply {reply_id} is not awaiting review")
        reply.resolution, reply.resolved_by = body.decision, resolver
        store.gaps[reply.transaction_id].status = "cleared" if body.decision == "accepted" else "open"
    return reply
