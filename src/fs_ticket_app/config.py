"""Application configuration settings for the Full-Stack Ticket & Task Portal."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Immutable runtime configuration loaded from environment variables."""

    app_name: str = "Full-Stack Ticket & Task Portal"
    secret_key: str = os.getenv(
        "JWT_SECRET_KEY",
        "dev-only-secret-key-change-in-production-min32b",
    )
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./tickets.db")
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "5.0"))
    llm_api_key: str | None = os.getenv("LLM_API_KEY")


settings = Settings()
