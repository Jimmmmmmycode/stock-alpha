from __future__ import annotations

from datetime import datetime

import pandas as pd

STRATEGY_NAME = "trend"
REASON = "MA20高于MA60，收盘价站上MA20，日收益为正"


def generate_trend_signals(factor_df: pd.DataFrame) -> pd.DataFrame:
    if factor_df.empty:
        return _empty_signal_df()

    df = factor_df.copy()
    condition = (
        (df["ma20"] > 0)
        & (df["ma60"] > 0)
        & (df["ma20"] > df["ma60"])
        & (df["close"] > df["ma20"])
        & (df["return_1d"] > 0)
    )

    selected = df.loc[condition, ["trade_date", "symbol", "close", "ma20", "ma60", "return_1d"]].copy()
    if selected.empty:
        return _empty_signal_df()

    trend_ratio = (selected["ma20"] / selected["ma60"] - 1.0).clip(lower=0)
    selected["strategy_name"] = STRATEGY_NAME
    selected["signal"] = 1
    selected["reason"] = REASON
    selected["score"] = ((trend_ratio * 100) + (selected["return_1d"] * 100)).round(4)
    selected["created_at"] = datetime.now().replace(microsecond=0)
    return selected[
        ["trade_date", "symbol", "strategy_name", "signal", "reason", "score", "created_at"]
    ].reset_index(drop=True)


def _empty_signal_df() -> pd.DataFrame:
    return pd.DataFrame(
        columns=["trade_date", "symbol", "strategy_name", "signal", "reason", "score", "created_at"]
    )
