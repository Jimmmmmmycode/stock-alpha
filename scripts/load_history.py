from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.jobs.admin import run_history_load  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load A-share history into ClickHouse")
    parser.add_argument("--symbols", help="Comma separated symbols, e.g. 000001,600519")
    parser.add_argument("--start-date", help="YYYY-MM-DD")
    parser.add_argument("--end-date", help="YYYY-MM-DD")
    parser.add_argument("--full-reload", action="store_true", help="Reload from start date instead of incremental update")
    parser.add_argument("--refresh-stock-info", action="store_true", help="Refresh stock_info before loading data")
    return parser.parse_args()


def parse_optional_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def main() -> None:
    args = parse_args()
    symbols = [item.strip() for item in args.symbols.split(",") if item.strip()] if args.symbols else None
    summary = run_history_load(
        symbols=symbols,
        start_date=parse_optional_date(args.start_date),
        end_date=parse_optional_date(args.end_date),
        full_reload=args.full_reload,
        refresh_stock_info=args.refresh_stock_info,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
