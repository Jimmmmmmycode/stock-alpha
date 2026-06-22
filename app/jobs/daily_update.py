from __future__ import annotations

from datetime import date
from typing import Iterable

from app.jobs.admin import run_history_load


def run_daily_update(
    symbols: Iterable[str] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    full_reload: bool = False,
    refresh_stock_info: bool = False,
) -> dict:
    return run_history_load(
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        full_reload=full_reload,
        refresh_stock_info=refresh_stock_info,
    )
