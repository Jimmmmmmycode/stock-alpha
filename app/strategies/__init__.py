from __future__ import annotations

import pandas as pd

from app.strategies.breakout import generate_breakout_signals
from app.strategies.trend import generate_trend_signals


def build_strategy_signals(factor_df: pd.DataFrame) -> pd.DataFrame:
    frames = [generate_breakout_signals(factor_df), generate_trend_signals(factor_df)]
    frames = [frame for frame in frames if not frame.empty]
    if not frames:
        return pd.DataFrame(
            columns=[
                "trade_date",
                "symbol",
                "strategy_name",
                "signal",
                "reason",
                "score",
                "created_at",
            ]
        )
    return pd.concat(frames, ignore_index=True).sort_values(["trade_date", "strategy_name", "score"], ascending=[True, True, False])
