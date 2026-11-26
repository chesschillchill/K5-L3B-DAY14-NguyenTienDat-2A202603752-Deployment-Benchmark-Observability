"""Settings supplied by the process environment."""

import os
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Settings:
    port: int = int(os.getenv("PORT", "8000"))
    environment: str = os.getenv("ENVIRONMENT", "development")
    agent_api_key: str = os.getenv("AGENT_API_KEY", "")
    redis_url: str = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "10"))
    daily_budget_usd: Decimal | None = (
        Decimal(os.environ["DAILY_BUDGET_USD"]) if os.getenv("DAILY_BUDGET_USD") else None
    )
    monthly_budget_usd: Decimal = Decimal(os.getenv("MONTHLY_BUDGET_USD", "10"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()


settings = Settings()
