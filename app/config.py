from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
ENV_PATH = BASE_DIR / ".env"
load_dotenv(ENV_PATH)


def _get_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class Settings:
    clickhouse_host: str = os.getenv("CLICKHOUSE_HOST", "")
    clickhouse_port: int = int(os.getenv("CLICKHOUSE_PORT", "8443"))
    clickhouse_user: str = os.getenv("CLICKHOUSE_USER", "default")
    clickhouse_password: str = os.getenv("CLICKHOUSE_PASSWORD", "")
    clickhouse_database: str = os.getenv("CLICKHOUSE_DATABASE", "default")
    clickhouse_secure: bool = _get_bool("CLICKHOUSE_SECURE", True)
    api_host: str = os.getenv("API_HOST", "0.0.0.0")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    app_env: str = os.getenv("APP_ENV", "dev")
    cors_allow_origins_raw: str = os.getenv(
        "CORS_ALLOW_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    job_max_workers: int = int(os.getenv("JOB_MAX_WORKERS", "2"))
    akshare_adjust: str = os.getenv("AKSHARE_ADJUST", "qfq")
    akshare_disable_proxy: bool = _get_bool("AKSHARE_DISABLE_PROXY", False)
    akshare_max_retries: int = int(os.getenv("AKSHARE_MAX_RETRIES", "3"))
    akshare_retry_delay_seconds: float = float(os.getenv("AKSHARE_RETRY_DELAY_SECONDS", "1.5"))
    akshare_timeout_seconds: float = float(os.getenv("AKSHARE_TIMEOUT_SECONDS", "15"))
    history_start_date: str = os.getenv("HISTORY_START_DATE", "2018-01-01")
    default_stock_symbols_raw: str = os.getenv("DEFAULT_STOCK_SYMBOLS", "")
    enable_scheduler: bool = _get_bool("ENABLE_SCHEDULER", False)
    scheduler_hour: int = int(os.getenv("SCHEDULER_HOUR", "18"))
    scheduler_minute: int = int(os.getenv("SCHEDULER_MINUTE", "0"))
    scheduler_timezone: str = os.getenv("SCHEDULER_TIMEZONE", "Asia/Shanghai")

    @property
    def default_stock_symbols(self) -> list[str]:
        if not self.default_stock_symbols_raw.strip():
            return []
        return [
            item.strip()
            for item in self.default_stock_symbols_raw.split(",")
            if item.strip()
        ]

    @property
    def cors_allow_origins(self) -> list[str]:
        return [
            item.strip()
            for item in self.cors_allow_origins_raw.split(",")
            if item.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
