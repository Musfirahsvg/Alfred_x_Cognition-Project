from .models import Gap, Transaction, VatRisk

# UK: purchases over £250 need a full VAT invoice to reclaim input VAT.
FULL_VAT_INVOICE_THRESHOLD = 250.0
RISK_WEIGHT = {VatRisk.high: 1.0, VatRisk.medium: 0.5, VatRisk.low: 0.0}


def vat_risk(t: Transaction) -> VatRisk:
    if t.vat_rate <= 0:
        return VatRisk.low
    if t.amount >= FULL_VAT_INVOICE_THRESHOLD:
        return VatRisk.high
    return VatRisk.medium


def vat_at_risk(t: Transaction) -> float:
    return round(t.amount * t.vat_rate / (1 + t.vat_rate), 2) if t.vat_rate > 0 else 0.0


def rank_gaps(unmatched: list[Transaction]) -> list[Gap]:
    gaps = []
    for t in unmatched:
        risk = vat_risk(t)
        gaps.append(
            Gap(
                transaction=t,
                vat_risk=risk,
                vat_at_risk=vat_at_risk(t),
                priority=round(t.amount * (1 + RISK_WEIGHT[risk]), 2),
            )
        )
    gaps.sort(key=lambda g: (-g.priority, g.transaction.id))
    return gaps
