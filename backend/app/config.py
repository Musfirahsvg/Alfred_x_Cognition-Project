import os
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

API_DIR = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    """Treat empty values (e.g. copied from .env.example) as unset."""
    return os.getenv(name) or default


def fixtures_dir() -> Path:
    return Path(_env("FIXTURES_DIR", str(API_DIR.parent / "data")))


DATE_WINDOW_DAYS = int(_env("MATCH_DATE_WINDOW_DAYS", "3"))
AMOUNT_TOLERANCE = Decimal(_env("MATCH_AMOUNT_TOLERANCE", "0.01"))
MERCHANT_MIN_SCORE = float(_env("MATCH_MERCHANT_MIN_SCORE", "70"))


def cors_origins() -> list[str]:
    raw = _env("CORS_ORIGINS", "*")
    return [o.strip() for o in raw.split(",") if o.strip()]


def webhook_secret() -> str | None:
    return os.getenv("WEBHOOK_SECRET") or None


def accountant_api_key() -> str | None:
    return os.getenv("ACCOUNTANT_API_KEY") or None
