"""Regenerate the receipt images in fixtures/receipts/ (python fixtures/make_receipts.py)."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

RECEIPTS = {
    "01_tesco.png": ["TESCO EXPRESS", "Kings Road, London", "Date: 03/11/2026", "Printer paper   42.18", "VAT 20%          7.03", "TOTAL           42.18"],
    "02_amazon.png": ["Amazon.co.uk", "Order 204-2K4LP", "Date: 05/11/2026", "USB-C dock     129.99", "VAT 20%         21.67", "TOTAL          129.99"],
    "03_uber.png": ["Uber", "Trip receipt", "Date: 06/11/2026", "Fare            18.40", "VAT 20%          3.07", "TOTAL           18.40"],
    "04_pret.png": ["Pret A Manger", "Shop 0142", "Date: 12/11/2026", "Coffee + wrap    7.85", "VAT 20%          1.31", "TOTAL            7.85"],
    "05_wework.png": ["WeWork", "Hot desk membership", "Date: 25/11/2026", "Desk           450.00", "VAT 20%         75.00", "TOTAL          450.00"],
    "06_ryman.png": ["Ryman Stationery", "Store 0331", "Date: 20/11/2026", "Notebooks       23.60", "VAT 20%          3.93", "TOTAL           23.60"],
    "07_shell.png": ["Shell", "Kings Road", "Date: 21/11/2026", "Unleaded        65.02", "VAT 20%         10.84", "TOTAL           65.02"],
}


def render(lines: list[str], path: Path) -> None:
    font = ImageFont.truetype(FONT, 28)
    img = Image.new("RGB", (560, 60 + 48 * len(lines)), "white")
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        draw.text((30, 30 + 48 * i), line, fill="black", font=font)
    img.save(path)


if __name__ == "__main__":
    out = Path(__file__).parent / "receipts"
    out.mkdir(exist_ok=True)
    for name, lines in RECEIPTS.items():
        render(lines, out / name)
