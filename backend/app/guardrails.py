"""Hard rule: the agent never approves a money change itself.

Every approval or resolution goes through `require_human`, and any reply that touches
money movement (bank details, payee, amounts, refunds) is forced to `held`.
"""

import re

AGENT_ACTORS = {"", "agent", "alfred", "callback", "ai", "bot", "system", "llm", "auto", "n8n"}

BANK_DETAILS_RE = re.compile(
    r"\b(bank(?:ing)? details?|bank accounts?|account (numbers?|no\.?|details)|sort[ -]?codes?|iban|swift|bic|"
    r"routing number|new account|different account|(?:change|update|replace) "
    r"(?:of |to )?(?:(?:my|our|the|your|a) )?(?:bank|account|payee)|(?:new|different) payee|"
    r"(update|updated|change|changed|new) (bank|payment) (details|info|information))\b",
    re.IGNORECASE,
)
MONEY_CHANGE_RE = re.compile(
    r"\b(refund|reimburse|chargeback|pay (it|them|us|me|to)|send (the )?(money|payment)|transfer|"
    r"wire|(change|correct|adjust|amend|increase|decrease) (the )?(amount|invoice|payment|total)|"
    r"wrong amount|overpaid|underpaid)\b",
    re.IGNORECASE,
)


class AgentApprovalError(PermissionError):
    pass


def is_agent(actor: str | None) -> bool:
    return (actor or "").strip().lower() in AGENT_ACTORS


def require_human(actor: str | None, action: str) -> str:
    if is_agent(actor):
        raise AgentApprovalError(f"{action} requires a human accountant; '{actor or ''}' is not allowed")
    return actor.strip()


def mentions_bank_details(text: str) -> bool:
    return bool(BANK_DETAILS_RE.search(text))


def mentions_money_change(text: str) -> bool:
    return mentions_bank_details(text) or bool(MONEY_CHANGE_RE.search(text))
