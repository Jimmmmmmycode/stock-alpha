from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from app.db.clickhouse import ClickHouseRepository, validate_strategy_name

HORIZONS = (5, 10, 20)


@dataclass(slots=True)
class BacktestEngine:
    repo: ClickHouseRepository | None = None

    def __post_init__(self) -> None:
        if self.repo is None:
            self.repo = ClickHouseRepository()

    def run(
        self,
        strategy_name: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> dict:
        strategy_name = validate_strategy_name(strategy_name)
        signals_df = self._load_signals(strategy_name, start_date, end_date)

        if signals_df.empty:
            return {
                "strategy_name": strategy_name,
                "signal_count": 0,
                "horizons": {f"{horizon}d": self._empty_summary() for horizon in HORIZONS},
                "samples": [],
            }

        price_df = self._load_prices(sorted(signals_df["symbol"].unique().tolist()))
        enriched_prices = self._attach_forward_returns(price_df)
        merged = signals_df.merge(
            enriched_prices,
            on=["trade_date", "symbol"],
            how="left",
        )

        return {
            "strategy_name": strategy_name,
            "signal_count": int(len(merged.index)),
            "horizons": {
                f"{horizon}d": self._summarize_returns(merged[f"return_{horizon}d"])
                for horizon in HORIZONS
            },
            "samples": merged.head(100).to_dict(orient="records"),
        }

    def _load_signals(
        self,
        strategy_name: str,
        start_date: date | None,
        end_date: date | None,
    ) -> pd.DataFrame:
        conditions = ["strategy_name = %(strategy_name)s", "signal = 1"]
        parameters: dict[str, object] = {"strategy_name": strategy_name}

        if start_date:
            conditions.append("trade_date >= %(start_date)s")
            parameters["start_date"] = start_date
        if end_date:
            conditions.append("trade_date <= %(end_date)s")
            parameters["end_date"] = end_date

        sql = f"""
            SELECT trade_date, symbol, score, reason
            FROM stock_signal_daily
            WHERE {' AND '.join(conditions)}
            ORDER BY trade_date, symbol
        """
        return self.repo.query_df(sql, parameters=parameters)

    def _load_prices(self, symbols: list[str]) -> pd.DataFrame:
        if not symbols:
            return pd.DataFrame(columns=["trade_date", "symbol", "close"])

        sql = """
            SELECT trade_date, symbol, close
            FROM stock_daily
            WHERE symbol IN %(symbols)s
            ORDER BY symbol, trade_date
        """
        return self.repo.query_df(sql, parameters={"symbols": tuple(symbols)})

    def _attach_forward_returns(self, price_df: pd.DataFrame) -> pd.DataFrame:
        if price_df.empty:
            columns = ["trade_date", "symbol"] + [f"return_{horizon}d" for horizon in HORIZONS]
            return pd.DataFrame(columns=columns)

        frames: list[pd.DataFrame] = []
        for _, group in price_df.groupby("symbol", sort=False):
            current = group.sort_values("trade_date").copy()
            for horizon in HORIZONS:
                current[f"return_{horizon}d"] = current["close"].shift(-horizon) / current["close"] - 1.0
            frames.append(current[["trade_date", "symbol"] + [f"return_{horizon}d" for horizon in HORIZONS]])
        return pd.concat(frames, ignore_index=True)

    @staticmethod
    def _summarize_returns(series: pd.Series) -> dict:
        clean = series.dropna()
        if clean.empty:
            return BacktestEngine._empty_summary()

        return {
            "count": int(clean.shape[0]),
            "win_rate": round(float((clean > 0).mean()), 4),
            "average_return": round(float(clean.mean()), 4),
            "max_loss": round(float(clean.min()), 4),
        }

    @staticmethod
    def _empty_summary() -> dict:
        return {
            "count": 0,
            "win_rate": 0.0,
            "average_return": 0.0,
            "max_loss": 0.0,
        }
