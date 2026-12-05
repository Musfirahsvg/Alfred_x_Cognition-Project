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
    r"\b(no|nope)\b(?!\s+(problems?|worries|bother|doubt|receipts?|invoices?)\b)|"
    r"\b(incorrect|wrong|not (correct|right|it|that|quite)|(isn'?t|wasn'?t|is not|was not) (right|correct|it|that))\b",
    re.I,
)
# "receipt no. 123", "invoice no. INV-123": a reference number, not a "no".
REF_NUMBER = re.compile(
    r"\b(receipt|invoice|order|po|ref(erence)?)[ \t]+(no\.?|number|#)[ \t]*#?[\w/-]*\d[\w/-]*", re.I
)
NO_RECEIPT = re.compile(r"\bno\s+(receipts?|invoices?)\b", re.I)
REFUSAL = re.compile(r"\b(can'?t|cannot|won'?t|unable|never)\b", re.I)
# Any negation makes a keyword "confirmation" unreliable, so the rules never auto-clear it.
NEGATION = re.compile(r"\b(not|don'?t|didn'?t|haven'?t|hasn'?t|doesn'?t|isn'?t|wasn'?t)\b", re.I)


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
    if DENIAL.search(REF_NUMBER.sub(" ", text)):
        return Classification(label=ReplyClass.held, reason="client says the guess is wrong")
    if NO_RECEIPT.search(text):
        if WAITING.search(text) and not REFUSAL.search(text):
            return Classification(label=ReplyClass.waiting, reason="no receipt yet — client will follow up")
        return Classification(label=ReplyClass.held, reason="client has no receipt")

    if use_llm:
        result = llm.llm_classify(text)
        if result is not None:
            return result

    if WAITING.search(text) and not REFUSAL.search(text):
        return Classification(label=ReplyClass.waiting, reason="client will follow up")
    if CLEARED.search(text) and not REFUSAL.search(text) and not NEGATION.search(text):
        return Classification(label=ReplyClass.cleared, reason="client confirmed")
    return Classification(label=ReplyClass.held, reason="unclear reply — needs accountant")
