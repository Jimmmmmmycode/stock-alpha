from __future__ import annotations

from datetime import date
from typing import Callable, Iterable

from app.config import BASE_DIR
from app.data.loader import StockDataLoader
from app.db.clickhouse import ClickHouseRepository

ProgressCallback = Callable[[int, int, str], None]


def init_clickhouse_schema(progress_callback: ProgressCallback | None = None) -> dict:
    schema_path = BASE_DIR / "app" / "db" / "schema.sql"
    sql = schema_path.read_text(encoding="utf-8")
    statements = [item.strip() for item in sql.split(";") if item.strip()]

    repo = ClickHouseRepository()
    executed_statements = 0
    total_statements = len(statements)
    if progress_callback:
        progress_callback(0, total_statements, "准备初始化 ClickHouse schema")

    for index, statement in enumerate(statements, start=1):
        repo.command(statement)
        executed_statements += 1
        if progress_callback:
            progress_callback(index, total_statements, f"已执行 schema 语句 {index}/{total_statements}")

    return {
        "schema_path": str(schema_path),
        "statements_executed": executed_statements,
        "success": True,
    }


def run_history_load(
    symbols: Iterable[str] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    full_reload: bool = False,
    refresh_stock_info: bool = False,
    progress_callback: ProgressCallback | None = None,
) -> dict:
    loader = StockDataLoader()
    return loader.run(
        symbols=symbols,
        start_date=start_date,
        end_date=end_date,
        full_reload=full_reload,
        refresh_stock_info=refresh_stock_info,
        progress_callback=progress_callback,
    )


def refresh_stock_universe(progress_callback: ProgressCallback | None = None) -> dict:
    loader = StockDataLoader()
    if progress_callback:
        progress_callback(0, 1, "开始刷新股票清单缓存")

    result = loader.refresh_stock_universe()

    if progress_callback:
        progress_callback(1, 1, f"股票清单刷新完成，共写入 {result['stock_count']} 只股票")

    return result
