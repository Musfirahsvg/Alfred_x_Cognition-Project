from datetime import date

from app.matching import match, merchant_score
from app.models import Receipt, Transaction
from app.ocr import parse_receipt_text


def tx(id, d, desc, amount):
    return Transaction(id=id, date=date.fromisoformat(d), description=desc, amount=amount, vat_rate=0.2)


def rc(id, d, merchant, amount):
    return Receipt(id=id, file=f"{id}.png", date=date.fromisoformat(d), merchant=merchant, amount=amount)


def test_matches_on_amount_date_window_and_fuzzy_merchant():
    t = [tx("T1", "2026-11-10", "PRET A MANGER 0142", 7.85)]
    r = [rc("R1", "2026-11-13", "Pret A Manger", 7.85)]
    [m] = match(t, r)
    assert (m.transaction_id, m.receipt_id, m.days_apart) == ("T1", "R1", 3)


def test_outside_three_day_window_is_unmatched():
    t = [tx("T1", "2026-11-10", "PRET A MANGER", 7.85)]
    assert match(t, [rc("R1", "2026-11-14", "Pret A Manger", 7.85)]) == []
    assert match(t, [rc("R1", "2026-11-06", "Pret A Manger", 7.85)]) == []


def test_amount_must_match():
    t = [tx("T1", "2026-11-10", "PRET A MANGER", 7.85)]
    assert match(t, [rc("R1", "2026-11-10", "Pret A Manger", 7.95)]) == []


def test_different_merchant_same_amount_is_unmatched():
    t = [tx("T1", "2026-11-20", "STAPLES UK 0331", 23.60)]
    assert match(t, [rc("R1", "2026-11-20", "Ryman Stationery", 23.60)]) == []


def test_each_receipt_matches_at_most_one_transaction():
    t = [tx("T1", "2026-11-01", "UBER *TRIP", 10.0), tx("T2", "2026-11-02", "UBER *TRIP", 10.0)]
    matches = match(t, [rc("R1", "2026-11-02", "Uber", 10.0)])
    assert [m.transaction_id for m in matches] == ["T2"]


def test_merchant_score_handles_bank_noise():
    assert merchant_score("AMZN MKTP UK*2K4LP", "Amazon.co.uk") >= 80
    assert merchant_score("WEWORK LONDON", "We Work") >= 80
    assert merchant_score("DELL COMPUTERS UK", "Uber") < 80


def test_parse_receipt_text_prefers_total_line():
    merchant, d, amount = parse_receipt_text(
        "Shell\nKings Road\nDate: 21/11/2026\nSubtotal 54.18\nVAT 20% 10.84\nTOTAL 65.02\n"
    )
    assert (merchant, d, amount) == ("Shell", date(2026, 11, 21), 65.02)


def test_blank_fixtures_dir_uses_bundled_fixtures(monkeypatch):
    from app import config

    monkeypatch.setenv("FIXTURES_DIR", "")
    assert (config.fixtures_dir() / "transactions.csv").exists()
