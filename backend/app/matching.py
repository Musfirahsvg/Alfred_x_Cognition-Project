import csv
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from rapidfuzz import fuzz

from . import config
from .models import Match, Receipt, Transaction

NOISE_TOKENS = {
    "ltd", "limited", "plc", "uk", "co", "com", "www", "store", "stores", "pmts", "mktplace",
    "payment", "card", "direct", "london", "the",
}


def load_transactions(path: Path) -> list[Transaction]:
    with path.open(newline="") as fh:
        return [
            Transaction(
                id=row["id"],
                date=date.fromisoformat(row["date"]),
                description=row["description"],
                amount=float(row["amount"]),
                currency=row.get("currency") or "GBP",
                category=(row.get("category") or "").lower(),
            )
            for row in csv.DictReader(fh)
        ]


def normalize_merchant(name: str) -> str:
    tokens = re.split(r"[^a-z]+", name.lower())
    return " ".join(t for t in tokens if t and t not in NOISE_TOKENS)


def merchant_score(a: str, b: str) -> float:
    na, nb = normalize_merchant(a), normalize_merchant(b)
    if not na or not nb:
        return 0.0
    return max(fuzz.token_set_ratio(na, nb), fuzz.partial_ratio(na, nb))


def candidate(txn: Transaction, receipt: Receipt) -> Match | None:
    if receipt.total is None or receipt.date is None or not receipt.merchant:
        return None
    delta_amount = abs(abs(Decimal(str(txn.amount))) - Decimal(str(receipt.total)))
    if delta_amount > config.AMOUNT_TOLERANCE:
        return None
    delta = abs((txn.date - receipt.date).days)
    if delta > config.DATE_WINDOW_DAYS:
        return None
    score = merchant_score(txn.description, receipt.merchant)
    if score < config.MERCHANT_MIN_SCORE:
        return None
    return Match(transaction_id=txn.id, receipt_file=receipt.file, merchant_score=score, date_delta_days=delta)


def match_receipts(transactions: list[Transaction], receipts: list[Receipt]) -> list[Match]:
    """One-to-one greedy match: best merchant score first, then closest date."""
    spend = [t for t in transactions if t.amount < 0]
    candidates = [m for t in spend for r in receipts if (m := candidate(t, r))]
    candidates.sort(key=lambda m: (-m.merchant_score, m.date_delta_days))
    used_txn, used_receipt, matches = set(), set(), []
    for m in candidates:
        if m.transaction_id in used_txn or m.receipt_file in used_receipt:
            continue
        used_txn.add(m.transaction_id)
        used_receipt.add(m.receipt_file)
        matches.append(m)
    return matches
