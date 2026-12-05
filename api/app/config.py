import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

API_DIR = Path(__file__).resolve().parent.parent


def fixtures_dir() -> Path:
    return Path(os.getenv("FIXTURES_DIR") or API_DIR / "fixtures")


def openai_api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or None


def openai_base_url() -> str | None:
    return os.getenv("OPENAI_BASE_URL") or None


def openai_model() -> str:
    return os.getenv("OPENAI_MODEL", "gpt-4o-mini")


def n8n_outbound_webhook_url() -> str | None:
    return os.getenv("N8N_OUTBOUND_WEBHOOK_URL") or None


def n8n_webhook_secret() -> str | None:
    return os.getenv("N8N_WEBHOOK_SECRET") or None


def cors_origins() -> list[str]:
    return [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
