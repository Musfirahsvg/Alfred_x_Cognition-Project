import re

from .guardrails import mentions_bank_details, mentions_money_change
from .models import ReplyStatus

NEGATIVE_RE = re.compile(
    r"\b(no|nope|nah)\b(?!\s+(problems?|worries|receipts?|invoices?)\b)"
    r"|^\s*not\b|\b(wrong|incorrect)\b|(?<!not )(?<!wasn't )(?<!wasnt )\b(personal|private)\b"
    r"|\b(that'?s|it'?s|it was|was) not\b|\bnot (right|correct|business|ours|mine)\b|\bwasn'?t\b(?! (personal|private)\b)"
    r"|\b(fraud|scam|unauthori[sz]ed|don'?t recogni[sz]e|can'?t|cannot|won'?t|unable|never)\b",
    re.I,
)
REFERENCE_RE = re.compile(
    r"\b(receipt|invoice|order|ref(?:erence)?)\s+(?P<marker>no)\.?\s*[\w/-]*\d[\w/-]*",
    re.I,
)
RETRACTION_RE = re.compile(r"\b(forgot to (?:attach|send)|scratch that|wrong (?:file|receipt)|ignore that)\b", re.I)
NO_PROOF_RE = re.compile(
    r"\bno\s+(receipts?|invoices?)\b"
    r"|\b(?:not|isn['’]?t|aren['’]?t|wasn['’]?t|weren['’]?t|hasn['’]?t been|haven['’]?t been)"
    r"\s+(?:attached|sent|uploaded|included)\b"
    r"|\b(?:didn['’]?t|haven['’]?t|hasn['’]?t|did not|have not|has not)"
    r"\s+(?:attach(?:ed)?|send|sent|upload(?:ed)?|include(?:d)?)\b",
    re.I,
)
ATTACHED_COPY_RE = re.compile(
    r"(?:^|[.!;,]\s*|\bbut\s+)(?:a|the) copy(?: of the (?:receipt|invoice))? "
    r"(?:is|was|has been) (?:attached|sent|uploaded)\b",
    re.I,
)
WAITING_RE = re.compile(
    r"\b(will|i'?ll|we'?ll|later|tomorrow|tonight|next week|monday|tuesday|wednesday|thursday|friday|"
    r"need to (check|find|look|ask)|let me (check|find|look)|looking for|not sure yet|bear with|soon|"
    r"give me|haven'?t (got|found))\b",
    re.I,
)
CLEARED_RE = re.compile(
    r"\b(yes|yep|yeah|yup|correct|that'?s right|confirmed?|exactly|spot on|right|"
    r"attached|here'?s the receipt|sent (it|the receipt)|uploaded)\b",
    re.I,
)


def classify_reply(text: str) -> tuple[ReplyStatus, str, bool]:
    """Return (status, reason, money_change). Money changes are always held for a human."""
    if mentions_bank_details(text):
        return "held", "Mentions bank details: always held for the accountant", True
    if mentions_money_change(text):
        return "held", "Requests a money change: needs accountant approval", True
    if RETRACTION_RE.search(text):
        return "held", "Client retracted or disputed proof: accountant to review", False
    reference_markers = {match.start("marker") for match in REFERENCE_RE.finditer(text)}
    if any(match.start() not in reference_markers for match in NEGATIVE_RE.finditer(text)):
        return "held", "Client disagrees with our guess: accountant to review", False
    if WAITING_RE.search(text):
        return "waiting", "Client will follow up", False
    denials = list(NO_PROOF_RE.finditer(text))
    if denials and not ATTACHED_COPY_RE.search(text, denials[-1].end()):
        return "held", "Client has not provided a receipt or invoice", False
    if CLEARED_RE.search(text):
        return "cleared", "Client confirmed the guess", False
    return "held", "Could not classify confidently: accountant to review", False
