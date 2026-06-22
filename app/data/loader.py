from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable, Iterable

import pandas as pd

from app.config import Settings, get_settings
from app.data.akshare_client import AkshareClient
from app.db.clickhouse import ClickHouseRepository, validate_symbol
from app.factors.calculator import FactorCalculator
from app.strategies import build_strategy_signals

ProgressCallback = Callable[[int, int, str], None]


@dataclass(slots=True)
class StockDataLoader:
    repo: ClickHouseRepository | None = None
    ak_client: AkshareClient | None = None
    factor_calculator: FactorCalculator | None = None
    settings: Settings = field(default_factory=get_settings, init=False)

    def __post_init__(self) -> None:
        if self.repo is None:
            self.repo = ClickHouseRepository()
        if self.ak_client is None:
            self.ak_client = AkshareClient()
        if self.factor_calculator is None:
            self.factor_calculator = FactorCalculator()

    def run(
        self,
        symbols: Iterable[str] | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        full_reload: bool = False,
        refresh_stock_info: bool = False,
        progress_callback: ProgressCallback | None = None,
    ) -> dict:
        end_date = end_date or date.today()
        target_symbols = self.resolve_symbols(symbols)
        total_steps = len(target_symbols)
        should_refresh_stock_info = refresh_stock_info or self._stock_info_is_empty()
        if should_refresh_stock_info:
            total_steps += 1

        summary = {
            "symbols_requested": len(target_symbols),
            "symbols_processed": [],
            "skipped": [],
            "failed": [],
            "stock_info_rows": 0,
            "daily_rows": 0,
            "factor_rows": 0,
            "signal_rows": 0,
        }
        completed_steps = 0

        if progress_callback:
            progress_callback(completed_steps, total_steps, "准备导入历史数据")

        if should_refresh_stock_info:
            if progress_callback:
                progress_callback(completed_steps, total_steps, "刷新股票基础信息")
            summary["stock_info_rows"] = self.load_stock_info(target_symbols)
            completed_steps += 1
            if progress_callback:
                progress_callback(
                    completed_steps,
                    total_steps,
                    f"股票基础信息刷新完成，共写入 {summary['stock_info_rows']} 行",
                )

        for symbol in target_symbols:
            try:
                if progress_callback:
                    progress_callback(
                        completed_steps,
                        total_steps,
                        f"开始处理 {symbol}",
                    )
                actual_start = self._resolve_start_date(symbol, start_date, end_date, full_reload)
                if actual_start is None:
                    summary["skipped"].append(symbol)
                    completed_steps += 1
                    if progress_callback:
                        progress_callback(
                            completed_steps,
                            total_steps,
                            f"{symbol} 已是最新数据，跳过",
                        )
                    continue

                daily_df = self.ak_client.get_daily_history(symbol, start_date=actual_start, end_date=end_date)
                if daily_df.empty:
                    summary["skipped"].append(symbol)
                    completed_steps += 1
                    if progress_callback:
                        progress_callback(
                            completed_steps,
                            total_steps,
                            f"{symbol} 未返回数据，跳过",
                        )
                    continue

                self.repo.delete_date_range(
                    table="stock_daily",
                    symbol=symbol,
                    date_column="trade_date",
                    start_date=daily_df["trade_date"].min(),
                    end_date=daily_df["trade_date"].max(),
                )
                summary["daily_rows"] += self.repo.insert_df("stock_daily", daily_df)

                factor_count, signal_count = self.rebuild_symbol(symbol)
                summary["factor_rows"] += factor_count
                summary["signal_rows"] += signal_count
                summary["symbols_processed"].append(symbol)
                completed_steps += 1
                if progress_callback:
                    progress_callback(
                        completed_steps,
                        total_steps,
                        f"{symbol} 导入完成，写入日线 {len(daily_df.index)} 行",
                    )
            except Exception as exc:  # pragma: no cover - defensive path for remote services
                summary["failed"].append({"symbol": symbol, "error": str(exc)})
                completed_steps += 1
                if progress_callback:
                    progress_callback(
                        completed_steps,
                        total_steps,
                        f"{symbol} 导入失败: {exc}",
                    )

        return summary

    def load_stock_info(self, symbols: Iterable[str] | None = None) -> int:
        target_symbols = {validate_symbol(item) for item in symbols or []}
        if not target_symbols:
            return 0

        info_df = self.ak_client.get_stock_universe()
        info_df = info_df[info_df["symbol"].isin(target_symbols)].copy()
        if info_df.empty:
            return 0

        for symbol in info_df["symbol"].tolist():
            self.repo.delete_symbol("stock_info", symbol)
        return self.repo.insert_df("stock_info", info_df)

    def refresh_stock_universe(self) -> dict:
        info_df = self.ak_client.get_stock_universe()
        if info_df.empty:
            return {
                "stock_count": 0,
                "markets": [],
                "updated_at": None,
            }

        self.repo.truncate_table("stock_info")
        inserted_rows = self.repo.insert_df("stock_info", info_df)
        latest_updated_at = info_df["updated_at"].max() if "updated_at" in info_df.columns else None
        return {
            "stock_count": inserted_rows,
            "markets": sorted(info_df["market"].dropna().astype(str).unique().tolist()),
            "updated_at": latest_updated_at,
        }

    def rebuild_symbol(self, symbol: str) -> tuple[int, int]:
        daily_df = self.repo.get_stock_daily(symbol)
        if daily_df.empty:
            return 0, 0

        factor_df = self.factor_calculator.calculate(daily_df)
        self.repo.delete_symbol("stock_factor_daily", symbol)
        factor_count = self.repo.insert_df("stock_factor_daily", factor_df)

        signal_df = build_strategy_signals(factor_df)
        self.repo.delete_symbol("stock_signal_daily", symbol)
        signal_count = self.repo.insert_df("stock_signal_daily", signal_df) if not signal_df.empty else 0
        return factor_count, signal_count

    def resolve_symbols(self, symbols: Iterable[str] | None = None) -> list[str]:
        if symbols:
            return sorted({validate_symbol(item) for item in symbols})

        if self.settings.default_stock_symbols:
            return sorted({validate_symbol(item) for item in self.settings.default_stock_symbols})

        stored_symbols = self.repo.get_all_symbols()
        if stored_symbols:
            return sorted({validate_symbol(item) for item in stored_symbols})

        universe_df = self.ak_client.get_stock_universe()
        return sorted(universe_df["symbol"].astype(str).tolist())

    def _stock_info_is_empty(self) -> bool:
        return self.repo.query_scalar("SELECT count() FROM stock_info") == 0

    def _resolve_start_date(
        self,
        symbol: str,
        start_date: date | None,
        end_date: date,
        full_reload: bool,
    ) -> date | None:
        if start_date:
            return start_date

        if full_reload:
            return date.fromisoformat(self.settings.history_start_date)

        latest = self.repo.get_latest_trade_date(symbol)
        if latest is None:
            return date.fromisoformat(self.settings.history_start_date)

        next_date = latest + timedelta(days=1)
        if next_date > end_date:
            return None
        return next_date
