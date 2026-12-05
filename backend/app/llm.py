import json
import logging
import os
import re

from .guardrails import mentions_bank_details
from .models import Gap

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are Callback, a UK bookkeeping assistant writing to a small-business client on behalf of their "
    "accountant. For a bank transaction with no receipt, make your best guess at what it was first, then "
    "ask one short, friendly yes/no question so the client can confirm, and ask for the receipt. Never ask "
    "for or mention bank details, and never promise to move money. Reply as JSON: "
    '{"guess": "<short guess>", "question": "<message to the client>"}'
)

CATEGORY_GUESS = {
    "equipment": "office equipment",
    "software": "a software subscription",
    "fuel": "fuel for business travel",
    "meals": "a client or working lunch",
    "travel": "business travel",
    "rent": "your co-working desk",
    "tax": "a payment to HMRC",
    "groceries": "office supplies",
}


def fallback_draft(gap: Gap) -> dict:
    txn = gap.transaction
    guess = CATEGORY_GUESS.get(txn.category, "a business expense")
    question = (
        f"Hi! We think the £{abs(txn.amount):,.2f} payment to {txn.description} on "
        f"{txn.date:%d %b} was {guess}. Is that right? If so, could you send us the receipt?"
    )
    return {"guess": guess, "question": question}


def _client():
    if not os.getenv("OPENAI_API_KEY"):
        return None
    from openai import OpenAI

    return OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=os.getenv("OPENAI_BASE_URL") or None)


def _parse(content: str) -> dict | None:
    match = re.search(r"\{.*\}", content or "", re.S)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if isinstance(data.get("guess"), str) and isinstance(data.get("question"), str):
        return {"guess": data["guess"].strip(), "question": data["question"].strip()}
    return None


def draft_question(gap: Gap, client=None) -> dict:
    client = client or _client()
    if client is None:
        return fallback_draft(gap)
    txn = gap.transaction
    user = (
        f"Transaction: {txn.date.isoformat()} | {txn.description} | £{abs(txn.amount):.2f} | "
        f"bank category: {txn.category or 'unknown'} | VAT risk: {gap.vat_risk}"
    )
    try:
        resp = client.chat.completions.create(
            model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
            messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}],
            temperature=0.2,
        )
        parsed = _parse(resp.choices[0].message.content)
    except Exception:  # noqa: BLE001 - any provider error falls back to the template
        log.exception("LLM draft failed for %s", txn.id)
        parsed = None
    if parsed and mentions_bank_details(parsed["question"]):
        parsed = None
    return parsed or fallback_draft(gap)
