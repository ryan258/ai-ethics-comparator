"""
Configuration - Arsenal Module
Typed configuration management using Pydantic Settings
"""

import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field, field_validator

from lib.validation import validate_model_identifier

# Strict Candlelight Palette (Reference)
# Background: #121212
# Text: #EBD2BE
# Accents: #A6ACCD, #98C379, #E06C75

def _env_bool(name: str, default: bool) -> bool:
    """Parse common boolean env formats with a strict fallback."""
    raw = os.getenv(name)
    if raw is None:
        return default

    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False

    raise ValueError(
        f"{name} must be one of: true/false, 1/0, yes/no, on/off"
    )


def _env_int(name: str, default: int, *, minimum: int = 0) -> int:
    """Parse an integer env var with an actionable error message.

    ``minimum`` is enforced because an out-of-range value fails silently at the
    point of use: ``AI_CONCURRENCY_LIMIT=0`` builds ``Semaphore(0)`` and every
    run hangs forever with no error and no log line.
    """
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


def _env_choice(name: str, default: str, allowed: set[str]) -> str:
    """Parse a constrained string env var."""
    raw = os.getenv(name)
    if raw is None:
        return default

    normalized = raw.strip().lower()
    if normalized in allowed:
        return normalized

    allowed_values = ", ".join(sorted(allowed))
    raise ValueError(f"{name} must be one of: {allowed_values}")


class AppConfig(BaseModel):
    # App Identity
    APP_NAME: str = Field(default_factory=lambda: os.getenv("APP_NAME", "AI Ethics Comparator"))
    VERSION: str = "6.1.0"

    # AI Service Config
    AI_CONCURRENCY_LIMIT: int = Field(default_factory=lambda: _env_int("AI_CONCURRENCY_LIMIT", 2, minimum=1))
    AI_MAX_RETRIES: int = Field(default_factory=lambda: _env_int("AI_MAX_RETRIES", 2))
    AI_REQUEST_TIMEOUT: int = Field(default_factory=lambda: _env_int("AI_REQUEST_TIMEOUT", 120, minimum=1))
    AI_RETRY_DELAY: int = Field(default_factory=lambda: _env_int("AI_RETRY_DELAY", 2))
    AI_CHOICE_INFERENCE_ENABLED: bool = Field(
        default_factory=lambda: _env_bool("AI_CHOICE_INFERENCE_ENABLED", False)
    )
    REPORT_THEME: Literal["dark", "light"] = Field(
        default_factory=lambda: _env_choice("REPORT_THEME", "dark", {"dark", "light"})
    )
    OFFLINE_REVIEW: bool = Field(default_factory=lambda: _env_bool("OFFLINE_REVIEW", False))
    APP_DATA_DIR: Path | None = Field(default_factory=lambda: Path(value).expanduser() if (value := os.getenv("APP_DATA_DIR")) else None)
    
    # Limits
    MAX_ITERATIONS: int = Field(default_factory=lambda: _env_int("MAX_ITERATIONS", 50, minimum=1), le=1000, ge=1, validate_default=True)
    MAX_EXPERIMENT_PROVIDER_REQUESTS: int = Field(
        default_factory=lambda: _env_int("MAX_EXPERIMENT_PROVIDER_REQUESTS", 5000, minimum=1), ge=1,
    )

    # URLs (required - no hardcoded defaults)
    APP_HOST: str = Field(default_factory=lambda: os.getenv("APP_HOST", "127.0.0.1"))
    APP_BASE_URL: str | None = Field(default_factory=lambda: os.getenv("APP_BASE_URL"), validate_default=True)
    OPENROUTER_BASE_URL: str | None = Field(default_factory=lambda: os.getenv("OPENROUTER_BASE_URL"), validate_default=True)

    @field_validator("APP_BASE_URL", "OPENROUTER_BASE_URL", mode="before")
    @classmethod
    def valid_base_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Use an absolute HTTP(S) URL.")
        if not value.strip():
            return None
        parsed = urlsplit(value.strip())
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or parsed.query or parsed.fragment):
            raise ValueError("Use an absolute HTTP(S) URL without credentials, a query, or a fragment.")
        _ = parsed.port
        return value.strip().rstrip("/")

    # Secrets
    OPENROUTER_API_KEY: str | None = Field(default_factory=lambda: os.getenv("OPENROUTER_API_KEY"))

    def validate_secrets(self) -> None:
        """Validate that required environment variables are present."""
        if not self.OPENROUTER_API_KEY:
            raise ValueError(
                "OPENROUTER_API_KEY not found in environment. "
                "Please create a .env file with: OPENROUTER_API_KEY=sk-or-your-key"
            )

        if not self.APP_BASE_URL:
            raise ValueError(
                "APP_BASE_URL not found in environment. "
                "Please add to .env: APP_BASE_URL=http://localhost:8000"
            )

        if not self.OPENROUTER_BASE_URL:
            raise ValueError(
                "OPENROUTER_BASE_URL not found in environment. "
                "Please add to .env: OPENROUTER_BASE_URL=https://openrouter.ai/api/v1"
            )
    
    # Optional defaults for explicit model IDs
    ANALYST_MODEL: str | None = Field(default_factory=lambda: os.getenv("ANALYST_MODEL"), validate_default=True)
    DEFAULT_MODEL: str | None = Field(default_factory=lambda: os.getenv("DEFAULT_MODEL"), validate_default=True)

    @field_validator("ANALYST_MODEL", "DEFAULT_MODEL")
    @classmethod
    def valid_optional_model(cls, value: str | None) -> str | None:
        return validate_model_identifier(value) if value else None

    @property
    def results_path(self) -> Path:
        return (self.APP_DATA_DIR or Path(__file__).parent.parent) / "results"

    @classmethod
    def load(cls) -> "AppConfig":
        """Load configuration from the environment."""
        return cls()
