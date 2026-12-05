import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

API_DIR = Path(__file__).resolve().parent.parent


def fixtures_dir() -> Path:
    return Path(os.getenv("FIXTURES_DIR", API_DIR / "fixtures"))


DATE_WINDOW_DAYS = int(os.getenv("MATCH_DATE_WINDOW_DAYS", "3"))
AMOUNT_TOLERANCE = float(os.getenv("MATCH_AMOUNT_TOLERANCE", "0.01"))
MERCHANT_MIN_SCORE = float(os.getenv("MATCH_MERCHANT_MIN_SCORE", "70"))


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "*")
    return [o.strip() for o in raw.split(",") if o.strip()]


def webhook_secret() -> str | None:
    return os.getenv("WEBHOOK_SECRET") or None
