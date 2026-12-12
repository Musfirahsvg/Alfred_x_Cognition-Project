"""Regenerate synthetic receipt images and OCR fallback text in data/receipts."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[2] / "data" / "receipts"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

RECEIPTS = {
    # matched: exact date, fuzzy merchant
    "tesco.png": ["TESCO", "Store 3021 London", "Date: 03/11/2026", "Milk 1.20", "Coffee 4.50", "TOTAL 48.20", "VAT 0.00"],
    # matched: receipt dated 2 days before the bank posting
    "amazon.png": ["Amazon.co.uk", "Order 204-1234567", "Date: 2026-11-02", "Monitor 360.00", "VAT 72.00", "TOTAL 432.00"],
    # matched: 1 day later
    "trainline.png": ["Trainline", "London to Leeds", "Date: 06/11/2026", "VAT 0.00", "TOTAL 126.40"],
    # matched
    "adobe.png": ["Adobe Systems", "Creative Cloud", "Date: 09/11/2026", "VAT 10.00", "TOTAL 59.99"],
    # NOT matched: date 6 days off (outside the 3-day window)
    "shell.png": ["Shell", "Forecourt M25", "Date: 16/11/2026", "Unleaded", "VAT 13.08", "TOTAL 78.50"],
    # NOT matched: amount differs
    "screwfix.png": ["Screwfix", "Direct", "Date: 20/11/2026", "Drill", "VAT 30.00", "TOTAL 180.00"],
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    font = ImageFont.truetype(FONT, 40)
    for name, lines in RECEIPTS.items():
        img = Image.new("L", (900, 120 + 70 * len(lines)), color=255)
        draw = ImageDraw.Draw(img)
        for i, line in enumerate(lines):
            draw.text((60, 60 + 70 * i), line, fill=0, font=font)
        img.save(OUT / name)
        (OUT / name).with_suffix(".txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("wrote", OUT / name)


if __name__ == "__main__":
    main()
