import csv
import re
from datetime import date
from pathlib import Path

from rapidfuzz import fuzz

from .models import Match, Receipt, Transaction

DATE_WINDOW_DAYS = 3
AMOUNT_TOLERANCE = 0.01
MERCHANT_THRESHOLD = 80.0
MIN_PARTIAL_LEN = 5

_NOISE = re.compile(
    r"\b(ltd|limited|plc|llc|inc|uk|gb|com|co|www|mktp|marketplace|stores?|express|"
    r"trip|payment|card|pos|london)\b"
)


def load_transactions(path: Path) -> list[Transaction]:
    with path.open(newline="") as f:
        return [
            Transaction(
                id=row["id"],
                date=date.fromisoformat(row["date"]),
                description=row["description"],
                amount=float(row["amount"]),
                vat_rate=float(row.get("vat_rate") or 0),
                category=row.get("category", ""),
            )
            for row in csv.DictReader(f)
        ]


def normalise_merchant(name: str) -> str:
    s = name.lower()
    s = s.replace("amzn", "amazon")
    s = re.sub(r"[^a-z ]+", " ", s)
    s = _NOISE.sub(" ", s)
    return " ".join(s.split())


def merchant_score(a: str, b: str) -> float:
    na, nb = normalise_merchant(a), normalise_merchant(b)
    if not na or not nb:
        return 0.0
    score = fuzz.token_set_ratio(na, nb)
    ca, cb = na.replace(" ", ""), nb.replace(" ", "")
    if min(len(ca), len(cb)) >= MIN_PARTIAL_LEN:
        score = max(score, fuzz.partial_ratio(ca, cb))
    return float(score)


def match(transactions: list[Transaction], receipts: list[Receipt]) -> list[Match]:
    candidates = []
    for r in receipts:
        if r.amount is None or r.date is None or not r.merchant:
            continue
        for t in transactions:
            if abs(t.amount - r.amount) > AMOUNT_TOLERANCE:
                continue
            days = abs((t.date - r.date).days)
            if days > DATE_WINDOW_DAYS:
                continue
            score = merchant_score(t.description, r.merchant)
            if score < MERCHANT_THRESHOLD:
                continue
            candidates.append(
                Match(transaction_id=t.id, receipt_id=r.id, merchant_score=score, days_apart=days)
            )

    candidates.sort(key=lambda m: (-m.merchant_score, m.days_apart))
    used_t, used_r, matches = set(), set(), []
    for m in candidates:
        if m.transaction_id in used_t or m.receipt_id in used_r:
            continue
        used_t.add(m.transaction_id)
        used_r.add(m.receipt_id)
        matches.append(m)
    return matches
