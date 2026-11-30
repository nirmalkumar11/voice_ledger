"""Configuration management loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

_PLACEHOLDER_KEYS = {
    "",
    "your-key-here",
    "your-gemini-key-here",
    "your-claude-key-here",
    "your_api_key",
    "placeholder",
    "changeme",
}


@dataclass(frozen=True)
class Settings:
    """Application settings with safe defaults when no .env file is present."""

    anthropic_api_key: str
    gemini_api_key: str
    model_name: str
    database_url: str
    cors_origins: list[str]
    llm_timeout_seconds: float
    pending_ttl_minutes: int
    fuzzy_threshold: int
    shop_timezone: str
    seed_on_start: bool

    @property
    def llm_provider(self) -> str | None:
        """Return 'gemini', 'anthropic', or None depending on which key is configured."""
        if self.gemini_api_key.strip() and self.gemini_api_key.strip().lower() not in _PLACEHOLDER_KEYS:
            return "gemini"
        if self.anthropic_api_key.strip() and self.anthropic_api_key.strip().lower() not in _PLACEHOLDER_KEYS:
            return "anthropic"
        return None

    @property
    def llm_enabled(self) -> bool:
        """Return True when any usable LLM API key is configured."""
        return self.llm_provider is not None


def _parse_bool(value: str | None, default: bool) -> bool:
    """Parse boolean environment variable string."""
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int) -> int:
    """Parse integer environment variable string with fallback."""
    if value is None or not value.strip():
        return default
    try:
        return int(value)
    except ValueError:
        return default


def _parse_float(value: str | None, default: float) -> float:
    """Parse float environment variable string with fallback."""
    if value is None or not value.strip():
        return default
    try:
        return float(value)
    except ValueError:
        return default


def get_settings() -> Settings:
    """Read current settings dynamically from environment variables."""
    cors_raw = os.getenv("CORS_ORIGINS", "*")
    cors_origins = [origin.strip() for origin in cors_raw.split(",") if origin.strip()]
    if not cors_origins:
        cors_origins = ["*"]

    raw_model = os.getenv("MODEL_NAME", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
    if gemini_key.strip() and gemini_key.strip().lower() not in _PLACEHOLDER_KEYS:
        if not raw_model or raw_model.startswith("claude-") or raw_model == "gemini-2.0-flash":
            model_name = "gemini-2.5-flash"
        else:
            model_name = raw_model
    elif anthropic_key.strip() and anthropic_key.strip().lower() not in _PLACEHOLDER_KEYS:
        model_name = raw_model or "claude-sonnet-5-5"
    else:
        model_name = raw_model or "gemini-2.5-flash"

    return Settings(
        anthropic_api_key=anthropic_key,
        gemini_api_key=gemini_key,
        model_name=model_name,
        database_url=os.getenv("DATABASE_URL", "sqlite:///./awaaz.db") or "sqlite:///./awaaz.db",
        cors_origins=cors_origins,
        llm_timeout_seconds=_parse_float(os.getenv("LLM_TIMEOUT_SECONDS"), 8.0),
        pending_ttl_minutes=_parse_int(os.getenv("PENDING_TTL_MINUTES"), 10),
        fuzzy_threshold=_parse_int(os.getenv("FUZZY_THRESHOLD"), 80),
        shop_timezone=os.getenv("SHOP_TIMEZONE", "Asia/Kolkata") or "Asia/Kolkata",
        seed_on_start=_parse_bool(os.getenv("SEED_ON_START"), True),
    )
