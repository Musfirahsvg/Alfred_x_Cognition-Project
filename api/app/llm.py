import json
import logging

from . import config
from .models import Classification, ReplyClass, Transaction

log = logging.getLogger(__name__)

CATEGORY_GUESS = {
    "equipment": "a piece of business equipment",
    "software": "a software subscription",
    "travel": "business travel",
    "rent": "office or desk rent",
    "office": "office supplies",
    "meals": "a client or team meal",
    "fuel": "fuel for a business journey",
}


def _client():
    key = config.openai_api_key()
    if not key:
        return None
    from openai import OpenAI

    return OpenAI(api_key=key, base_url=config.openai_base_url())


def _chat_json(system: str, user: str) -> dict | None:
    client = _client()
    if client is None:
        return None
    try:
        resp = client.chat.completions.create(
            model=config.openai_model(),
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        return json.loads(resp.choices[0].message.content or "{}")
    except Exception:
        log.exception("LLM call failed; using fallback")
        return None


def fallback_question(t: Transaction) -> tuple[str, str]:
    guess = CATEGORY_GUESS.get(t.category.lower(), "a business expense")
    text = (
        f"Hi! We're missing a receipt for £{t.amount:,.2f} at {t.description} on "
        f"{t.date:%d %b %Y}. We think this was {guess} — is that right? "
        "If so, could you reply with a photo of the receipt or invoice?"
    )
    return guess, text


DRAFT_SYSTEM = (
    "You are Alfred, a bookkeeping assistant writing to a small-business client on behalf of "
    "their accountant. For a bank transaction with no receipt, write ONE short, friendly, "
    "guess-first question: state your best guess of what it was, ask them to confirm, and ask "
    "for the receipt. Never ask for or mention bank details or payments. "
    'Reply as JSON: {"guess": "...", "question": "..."}'
)


def draft_question(t: Transaction) -> tuple[str, str]:
    data = _chat_json(
        DRAFT_SYSTEM,
        json.dumps(
            {
                "date": t.date.isoformat(),
                "merchant": t.description,
                "amount_gbp": t.amount,
                "category": t.category,
                "vat_rate": t.vat_rate,
            }
        ),
    )
    if data and data.get("guess") and data.get("question"):
        return str(data["guess"]), str(data["question"])
    return fallback_question(t)


CLASSIFY_SYSTEM = (
    "Classify a client's reply to a missing-receipt question. Labels: "
    "'cleared' = they confirmed and/or supplied the receipt; "
    "'waiting' = they will reply or send it later; "
    "'held' = anything unclear, disputed, or needing the accountant. "
    'Reply as JSON: {"label": "cleared|waiting|held", "reason": "..."}'
)


def llm_classify(text: str) -> Classification | None:
    data = _chat_json(CLASSIFY_SYSTEM, text)
    if not data:
        return None
    try:
        return Classification(label=ReplyClass(data["label"]), reason=str(data.get("reason", "llm")))
    except (KeyError, ValueError):
        return None
