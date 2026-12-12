from .models import Gap, Transaction, VatRisk

# Categories where input VAT is normally reclaimable, so a missing receipt costs money.
STANDARD_RATED = {"equipment", "software", "fuel", "meals", "rent", "travel", "subscriptions", "professional"}
# No VAT to reclaim (exempt / zero-rated / outside scope).
NO_VAT = {"tax", "salary", "wages", "bank_fees", "insurance", "income", "transfer", "groceries"}

# Above £250 HMRC requires a full VAT invoice rather than a simplified one.
FULL_INVOICE_THRESHOLD = 250.0
RISK_WEIGHT = {"high": 3.0, "medium": 2.0, "low": 1.0, "none": 0.1}


def vat_risk(txn: Transaction) -> VatRisk:
    amount = abs(txn.amount)
    if txn.category in NO_VAT:
        return "none"
    if txn.category in STANDARD_RATED:
        return "high" if amount >= FULL_INVOICE_THRESHOLD else "medium" if amount >= 50 else "low"
    return "medium" if amount >= 50 else "low"


def rank_gaps(unmatched: list[Transaction]) -> list[Gap]:
    gaps = []
    for txn in unmatched:
        risk = vat_risk(txn)
        gaps.append(
            Gap(
                transaction=txn,
                vat_risk=risk,
                risk_score=round(abs(txn.amount) * RISK_WEIGHT[risk], 2),
                reason=f"No receipt matched; VAT risk {risk}",
            )
        )
    gaps.sort(key=lambda g: (-g.risk_score, -abs(g.transaction.amount)))
    return gaps
