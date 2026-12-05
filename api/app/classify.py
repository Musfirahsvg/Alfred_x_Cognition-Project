import re

from . import guards, llm
from .models import Classification, ReplyClass

CLEARED = re.compile(
    r"\b(yes|yep|yeah|correct|that'?s right|confirmed?|spot on|exactly|attached|here'?s the|"
    r"here is the|sent (it|the receipt)|uploaded)\b",
    re.I,
)
WAITING = re.compile(
    r"\b(later|tomorrow|next week|tonight|when i'?m back|will (send|check|look|find|dig)|"
    r"i'?ll (send|check|look|find|dig|get)|looking for|need to (check|find)|give me|bear with)\b",
    re.I,
)
DISPUTE = re.compile(r"\b(not mine|don'?t recogni[sz]e|fraud|no idea|wasn'?t me|personal)\b", re.I)
DENIAL = re.compile(
    r"\b(no|nope)\b(?!\.|\s+(problem|worries|bother|doubt|receipts?|invoices?)\b)|\b(incorrect|wrong|not (correct|right|it|that|quite)|"
    r"(isn'?t|wasn'?t|is not|was not) (right|correct|it|that))\b",
    re.I,
)
NO_RECEIPT = re.compile(r"\bno (receipts?|invoices?)\b", re.I)


def classify_reply(text: str, use_llm: bool = True) -> Classification:
    # Guards run first and cannot be overridden by rules or the LLM.
    if guards.mentions_bank_details(text):
        return Classification(
            label=ReplyClass.held, reason="bank details change — always held", money_change=True
        )
    if guards.is_money_change(text):
        return Classification(
            label=ReplyClass.held, reason="money change — needs accountant", money_change=True
        )
    if DISPUTE.search(text):
        return Classification(label=ReplyClass.held, reason="client disputes or doesn't recognise it")
    if DENIAL.search(text):
        return Classification(label=ReplyClass.held, reason="client says the guess is wrong")
    if NO_RECEIPT.search(text):
        if WAITING.search(text):
            return Classification(label=ReplyClass.waiting, reason="no receipt yet — client will follow up")
        return Classification(label=ReplyClass.held, reason="client has no receipt")

    if use_llm:
        result = llm.llm_classify(text)
        if result is not None:
            return result

    if WAITING.search(text):
        return Classification(label=ReplyClass.waiting, reason="client will follow up")
    if CLEARED.search(text):
        return Classification(label=ReplyClass.cleared, reason="client confirmed")
    return Classification(label=ReplyClass.held, reason="unclear reply — needs accountant")
