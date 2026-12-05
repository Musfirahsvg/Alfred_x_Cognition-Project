from datetime import date

import pytest

from app.gaps import rank_gaps, vat_risk
from app.matching import match_receipts, merchant_score
from app.models import Receipt, Transaction
from app.ocr import parse_receipt_text


def txn(id="t1", d="2026-11-10", desc="AMAZON MKTPLACE PMTS", amount=-100.0, category="equipment"):
    return Transaction(id=id, date=date.fromisoformat(d), description=desc, amount=amount, category=category)


def receipt(file="r.png", merchant="Amazon.co.uk", d="2026-11-10", total=100.0):
    return Receipt(file=file, text="", merchant=merchant, date=date.fromisoformat(d), total=total)


def test_parse_receipt_text():
    r = parse_receipt_text("Amazon.co.uk\nDate: 02/11/2026\nVAT 72.00\nTOTAL 432.00\n", "a.png")
    assert (r.merchant, r.date, r.total, r.vat) == ("Amazon.co.uk", date(2026, 11, 2), 432.0, 72.0)


def test_parse_receipt_iso_and_month_name_dates():
    assert parse_receipt_text("X\n2026-11-02\nTOTAL 1.00").date == date(2026, 11, 2)
    assert parse_receipt_text("X\n2 Nov 2026\nTOTAL 1.00").date == date(2026, 11, 2)


@pytest.mark.parametrize(
    "raw, expected",
    [("3/11/2026", date(2026, 11, 3)), ("13/4/2026", date(2026, 4, 13)), ("3/4/2026", date(2026, 4, 3))],
)
def test_parse_unpadded_uk_date(raw, expected):
    assert parse_receipt_text(f"Shop\nDate: {raw}\nTOTAL 1.00").date == expected


@pytest.mark.parametrize("vat_line", ["TOTAL VAT 13.08", "VAT TOTAL 13.08"])
def test_tax_total_does_not_override_purchase_total(vat_line):
    r = parse_receipt_text(f"Shell\nTOTAL 78.50\n{vat_line}")
    assert (r.total, r.vat) == (78.50, 13.08)


def test_fuzzy_merchant():
    assert merchant_score("TESCO STORES 3021 LONDON", "TESCO") >= 90
    assert merchant_score("AMAZON MKTPLACE PMTS", "Amazon.co.uk") >= 90
    assert merchant_score("SHELL FORECOURT M25", "Tesco") < 70


@pytest.mark.parametrize("days, matched", [(0, True), (3, True), (-3, True), (4, False), (-6, False)])
def test_date_window(days, matched):
    t = txn()
    r = receipt(d=date.fromordinal(t.date.toordinal() + days).isoformat())
    assert bool(match_receipts([t], [r])) is matched


def test_amount_must_match():
    assert match_receipts([txn(amount=-100.0)], [receipt(total=100.50)]) == []


@pytest.mark.parametrize("amount, matched", [(-78.51, True), (-78.49, True), (-78.52, False)])
def test_amount_at_penny_tolerance_boundary(amount, matched):
    assert bool(match_receipts([txn(amount=amount)], [receipt(total=78.50)])) is matched


def test_merchant_must_match():
    assert match_receipts([txn()], [receipt(merchant="Screwfix")]) == []


def test_one_to_one_prefers_best():
    t1, t2 = txn(id="t1"), txn(id="t2", d="2026-11-12")
    matches = match_receipts([t1, t2], [receipt(d="2026-11-12")])
    assert [m.transaction_id for m in matches] == ["t2"]


def test_income_never_matched():
    assert match_receipts([txn(amount=100.0)], [receipt()]) == []


def test_vat_risk_and_ranking():
    big = txn(id="big", amount=-1299.0)
    small = txn(id="small", amount=-12.0, category="meals")
    tax = txn(id="tax", amount=-2400.0, category="tax")
    assert vat_risk(big) == "high" and vat_risk(small) == "low" and vat_risk(tax) == "none"
    assert [g.transaction.id for g in rank_gaps([small, tax, big])] == ["big", "tax", "small"]
