"""Hard rule: the agent never approves a money change (or sends anything) itself."""

import re

from fastapi import HTTPException

AGENT_ACTORS = {"agent", "alfred", "ai", "llm", "bot", "system", "automation", "n8n"}

BANK_DETAILS = re.compile(
    r"\b(bank\s*(details|account|acc)|account\s*(number|no\.?|details)|sort\s*code|iban|swift|bic|"
    r"routing\s*number|new\s*(account|bank)|(chang|switch)(e|ed|ing)?\s*(of\s*|my\s*|our\s*|the\s*)?banks?|payee\s*details)\b",
    re.I,
)
MONEY_CHANGE = re.compile(
    r"\b(refund|chargeback|change\s*(the\s*)?amount|different\s*amount|wrong\s*amount|"
    r"pay\s*(it\s*)?(to|into)|transfer\s*(it\s*)?to|send\s*(the\s*)?money|reissue\s*payment|"
    r"increase|decrease|write\s*off|overpaid|underpaid)\b",
    re.I,
)


class AgentApprovalError(PermissionError):
    pass


def is_agent(actor: str | None) -> bool:
    return not actor or not actor.strip() or actor.strip().lower() in AGENT_ACTORS


def mentions_bank_details(text: str) -> bool:
    return bool(BANK_DETAILS.search(text))


def is_money_change(text: str) -> bool:
    return mentions_bank_details(text) or bool(MONEY_CHANGE.search(text))


def require_human(actor: str | None, action: str) -> str:
    if is_agent(actor):
        raise AgentApprovalError(f"{action} requires a named accountant, not '{actor}'")
    return actor.strip()


def http_require_human(actor: str | None, action: str) -> str:
    try:
        return require_human(actor, action)
    except AgentApprovalError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e
