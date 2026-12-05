import re
from datetime import date, datetime
from pathlib import Path

from PIL import Image

from .models import Receipt

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}

_DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), "%Y-%m-%d"),
    (re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b"), "%d/%m/%Y"),
    (re.compile(r"\b(\d{2})\.(\d{2})\.(\d{4})\b"), "%d.%m.%Y"),
]
_AMOUNT = re.compile(r"(\d{1,3}(?:,\d{3})*\.\d{2})")
_TOTAL_LINE = re.compile(r"\b(total|amount due|balance due|to pay)\b", re.I)
_SKIP_TOTAL = re.compile(r"\b(sub\s*-?total|vat|tax)\b", re.I)


def ocr_image(path: Path) -> str:
    import pytesseract

    with Image.open(path) as img:
        return pytesseract.image_to_string(img.convert("L"))


def _parse_amount(s: str) -> float:
    return float(s.replace(",", ""))


def parse_receipt_text(text: str) -> tuple[str | None, date | None, float | None]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    merchant = next((ln for ln in lines if re.search(r"[A-Za-z]{2,}", ln)), None)

    found_date = None
    for pattern, fmt in _DATE_PATTERNS:
        m = pattern.search(text)
        if m:
            try:
                found_date = datetime.strptime(m.group(0), fmt).date()
                break
            except ValueError:
                continue

    amount = None
    for ln in lines:
        if _TOTAL_LINE.search(ln) and not _SKIP_TOTAL.search(ln):
            amounts = _AMOUNT.findall(ln)
            if amounts:
                amount = _parse_amount(amounts[-1])
    if amount is None:
        all_amounts = [_parse_amount(a) for a in _AMOUNT.findall(text)]
        amount = max(all_amounts) if all_amounts else None

    return merchant, found_date, amount


def load_receipts(receipts_dir: Path, ocr=ocr_image) -> list[Receipt]:
    receipts = []
    files = sorted(p for p in receipts_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS)
    for i, path in enumerate(files, start=1):
        text = ocr(path)
        merchant, found_date, amount = parse_receipt_text(text)
        receipts.append(
            Receipt(
                id=f"R{i:03d}",
                file=path.name,
                merchant=merchant,
                date=found_date,
                amount=amount,
                raw_text=text,
            )
        )
    return receipts
