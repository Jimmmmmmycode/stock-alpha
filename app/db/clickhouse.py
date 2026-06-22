from __future__ import annotations

import re
from datetime import date

import clickhouse_connect
import pandas as pd
from clickhouse_connect.driver.client import Client

from app.config import get_settings

SYMBOL_PATTERN = re.compile(r"^[0-9A-Za-z_.-]{1,32}$")
STRATEGY_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{1,31}$")


def validate_symbol(symbol: str) -> str:
    cleaned = symbol.strip()
    if not SYMBOL_PATTERN.fullmatch(cleaned):
        raise ValueError("invalid symbol")
    return cleaned


def validate_strategy_name(name: str) -> str:
    cleaned = name.strip().lower()
    if not STRATEGY_PATTERN.fullmatch(cleaned):
        raise ValueError("invalid strategy_name")
    return cleaned


def get_clickhouse_client() -> Client:
    settings = get_settings()
    if not settings.clickhouse_host:
        raise ValueError("CLICKHOUSE_HOST is not configured")

    return clickhouse_connect.get_client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        username=settings.clickhouse_user,
        password=settings.clickhouse_password,
        database=settings.clickhouse_database,
        secure=settings.clickhouse_secure,
    )


class ClickHouseRepository:
    def __init__(self, client: Client | None = None) -> None:
        self.client = client or get_clickhouse_client()

    def ping(self) -> bool:
        return self.query_scalar("SELECT 1") == 1

    def query(
        self,
        sql: str,
        parameters: dict | tuple | None = None,
        settings: dict | None = None,
    ):
        return self.client.query(sql, parameters=parameters, settings=settings)

    def command(
        self,
        sql: str,
        parameters: dict | tuple | None = None,
        settings: dict | None = None,
    ):
        return self.client.command(sql, parameters=parameters, settings=settings)

    def query_df(
        self,
        sql: str,
        parameters: dict | tuple | None = None,
        settings: dict | None = None,
    ) -> pd.DataFrame:
        return self.client.query_df(sql, parameters=parameters, settings=settings)

    def query_scalar(
        self,
        sql: str,
        parameters: dict | tuple | None = None,
        settings: dict | None = None,
    ):
        result = self.query(sql, parameters=parameters, settings=settings)
        if not result.result_rows:
            return None
        return result.result_rows[0][0]

    def insert_df(self, table: str, df: pd.DataFrame) -> int:
        if df.empty:
            return 0
        self.client.insert_df(table, df)
        return int(len(df.index))

    def truncate_table(self, table: str) -> None:
        self.command(f"TRUNCATE TABLE {table}")

    def get_latest_trade_date(self, symbol: str) -> date | None:
        symbol = validate_symbol(symbol)
        value = self.query_scalar(
            "SELECT max(trade_date) FROM stock_daily WHERE symbol = %(symbol)s",
            parameters={"symbol": symbol},
        )
        if value in (None, ""):
            return None
        if isinstance(value, date):
            return value
        return date.fromisoformat(str(value))

    def get_latest_signal_date(self, reference_date: date | None = None) -> date | None:
        parameters: dict[str, object] = {}
        sql = "SELECT max(trade_date) FROM stock_signal_daily"
        if reference_date:
            sql += " WHERE trade_date <= %(reference_date)s"
            parameters["reference_date"] = reference_date

        value = self.query_scalar(sql, parameters=parameters or None)
        if value in (None, ""):
            return None
        if isinstance(value, date):
            return value
        return date.fromisoformat(str(value))

    def get_stock_daily(self, symbol: str) -> pd.DataFrame:
        symbol = validate_symbol(symbol)
        return self.query_df(
            """
            SELECT trade_date, symbol, open, high, low, close, volume, amount, created_at
            FROM stock_daily
            WHERE symbol = %(symbol)s
            ORDER BY trade_date
            """,
            parameters={"symbol": symbol},
        )

    def get_all_symbols(self) -> list[str]:
        result = self.client.query("SELECT symbol FROM stock_info ORDER BY symbol")
        return [row[0] for row in result.result_rows]

    def delete_symbol(self, table: str, symbol: str) -> None:
        symbol = validate_symbol(symbol)
        self.command(
            f"ALTER TABLE {table} DELETE WHERE symbol = %(symbol)s",
            parameters={"symbol": symbol},
            settings={"mutations_sync": 2},
        )

    def delete_date_range(
        self,
        table: str,
        symbol: str,
        date_column: str,
        start_date: date,
        end_date: date,
    ) -> None:
        symbol = validate_symbol(symbol)
        self.command(
            f"""
            ALTER TABLE {table}
            DELETE WHERE symbol = %(symbol)s
              AND {date_column} >= %(start_date)s
              AND {date_column} <= %(end_date)s
            """,
            parameters={
                "symbol": symbol,
                "start_date": start_date,
                "end_date": end_date,
            },
            settings={"mutations_sync": 2},
        )
