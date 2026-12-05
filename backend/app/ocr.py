import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

from .models import Receipt

AMOUNT_RE = re.compile(r"(\d{1,3}(?:,\d{3})*|\d+)\.(\d{2})")
VAT_LINE_RE = re.compile(r"^(?:TOTAL\s+)?VAT\b")
DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), "%Y-%m-%d"),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), "%d/%m/%Y"),
    (re.compile(r"\b(\d{1,2}) ([A-Za-z]{3})[a-z]* (\d{4})\b"), "%d %b %Y"),
]
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


def ocr_image(path: Path) -> str:
    stat = path.stat()
    return _ocr_cached(str(path), stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=512)
def _ocr_cached(path: str, _mtime_ns: int, _size: int) -> str:
    import pytesseract
    from PIL import Image

    with Image.open(path) as img:
        return pytesseract.image_to_string(img)


def _amount(line: str) -> float | None:
    found = AMOUNT_RE.findall(line)
    if not found:
        return None
    whole, cents = found[-1]
    return float(f"{whole.replace(',', '')}.{cents}")


def _date(text: str) -> date | None:
    for pattern, fmt in DATE_PATTERNS:
        m = pattern.search(text)
        if m:
            try:
                return datetime.strptime(" ".join(m.groups()), fmt.replace("-", " ").replace("/", " ")).date()
            except ValueError:
                continue
    return None


def parse_receipt_text(text: str, file: str = "") -> Receipt:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    merchant = lines[0] if lines else None
    total = vat = None
    for line in lines:
        upper = line.upper()
        amount = _amount(line)
        if amount is None:
            continue
        if VAT_LINE_RE.match(upper):
            vat = amount
        elif "TOTAL" in upper and "SUB" not in upper:
            total = amount
    if total is None:
        amounts = [a for a in (_amount(ln) for ln in lines) if a is not None]
        total = max(amounts) if amounts else None
    return Receipt(file=file, text=text, merchant=merchant, date=_date(text), total=total, vat=vat)


def load_receipts(receipts_dir: Path, ocr=ocr_image) -> list[Receipt]:
    if not receipts_dir.exists():
        return []
    receipts = []
    for path in sorted(receipts_dir.iterdir()):
        if path.suffix.lower() in IMAGE_SUFFIXES:
            try:
                text = ocr(path)
            except (ImportError, OSError, RuntimeError):
                text = ""
            if not text.strip() and (sidecar := path.with_suffix(".txt")).is_file():
                text = sidecar.read_text(encoding="utf-8")
            receipts.append(parse_receipt_text(text, file=path.name))
    return receipts
