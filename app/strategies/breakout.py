from __future__ import annotations

from datetime import datetime

import pandas as pd

STRATEGY_NAME = "breakout"
REASON = "突破60日新高，成交量超过20日均量2倍，价格站上MA20"


def generate_breakout_signals(factor_df: pd.DataFrame) -> pd.DataFrame:
    if factor_df.empty:
        return _empty_signal_df()

    df = factor_df.copy()
    condition = (
        (df["high_60d"] > 0)
        & (df["avg_volume_20"] > 0)
        & (df["close"] >= df["high_60d"])
        & (df["volume"] >= df["avg_volume_20"] * 2)
        & (df["close"] > df["ma20"])
    )

    selected = df.loc[condition, ["trade_date", "symbol", "close", "high_60d", "volume", "avg_volume_20"]].copy()
    if selected.empty:
        return _empty_signal_df()

    breakout_ratio = (selected["close"] / selected["high_60d"] - 1.0).clip(lower=0)
    volume_ratio = selected["volume"] / selected["avg_volume_20"]
    selected["strategy_name"] = STRATEGY_NAME
    selected["signal"] = 1
    selected["reason"] = REASON
    selected["score"] = (volume_ratio * 10 + breakout_ratio * 100).round(4)
    selected["created_at"] = datetime.now().replace(microsecond=0)
    return selected[
        ["trade_date", "symbol", "strategy_name", "signal", "reason", "score", "created_at"]
    ].reset_index(drop=True)


def _empty_signal_df() -> pd.DataFrame:
    return pd.DataFrame(
        columns=["trade_date", "symbol", "strategy_name", "signal", "reason", "score", "created_at"]
    )
