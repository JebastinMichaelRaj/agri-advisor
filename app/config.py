"""Settings are read from environment variables (and an optional .env file)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be a whole number, got {raw!r}") from exc


def load_config(instance_path: str) -> dict:
    # Variables already set in the shell take priority over .env.
    load_dotenv(PROJECT_ROOT / ".env")

    secret = os.getenv("SECRET_KEY", "").strip()
    db_path = os.getenv("HISTORY_DB_PATH", "").strip() or str(Path(instance_path) / "history.db")

    return {
        # A random key means no secret ever lives in the source. Sessions (and
        # open forms) are invalidated on restart unless SECRET_KEY is set.
        "SECRET_KEY": secret or secrets.token_hex(32),
        "DEBUG": os.getenv("FLASK_DEBUG", "0").strip() == "1",
        "HOST": os.getenv("HOST", "").strip() or "127.0.0.1",
        "PORT": _int("PORT", 5000),
        "LOG_LEVEL": (os.getenv("LOG_LEVEL", "").strip() or "INFO").upper(),
        "LOG_TO_FILE": True,
        "HISTORY_DB_PATH": db_path,
        "WEATHER_PROVIDER": (os.getenv("WEATHER_PROVIDER", "").strip() or "auto").lower(),
        "OPENWEATHER_API_KEY": os.getenv("OPENWEATHER_API_KEY", "").strip(),
        "WEATHER_TIMEOUT_SECONDS": _int("WEATHER_TIMEOUT_SECONDS", 8),
        "WEATHER_CACHE_SECONDS": _int("WEATHER_CACHE_SECONDS", 600),
        "MAX_CONTENT_LENGTH": 64 * 1024,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "SESSION_COOKIE_HTTPONLY": True,
        "CSRF_ENABLED": True,
    }
