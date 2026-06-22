from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

FACTOR_COLUMNS = [
    "trade_date",
    "symbol",
    "close",
    "volume",
    "ma5",
    "ma20",
    "ma60",
    "avg_volume_20",
    "high_60d",
    "return_1d",
    "volatility_20",
    "updated_at",
]


@dataclass(slots=True)
class FactorCalculator:
    def calculate(self, daily_df: pd.DataFrame) -> pd.DataFrame:
        if daily_df.empty:
            return pd.DataFrame(columns=FACTOR_COLUMNS)

        df = daily_df.sort_values("trade_date").copy()
        df["ma5"] = df["close"].rolling(window=5, min_periods=5).mean()
        df["ma20"] = df["close"].rolling(window=20, min_periods=20).mean()
        df["ma60"] = df["close"].rolling(window=60, min_periods=60).mean()
        df["avg_volume_20"] = df["volume"].rolling(window=20, min_periods=20).mean().shift(1)
        df["high_60d"] = df["high"].rolling(window=60, min_periods=60).max().shift(1)
        df["return_1d"] = df["close"].pct_change().fillna(0.0)
        df["volatility_20"] = df["return_1d"].rolling(window=20, min_periods=20).std(ddof=0)
        df["updated_at"] = datetime.now().replace(microsecond=0)

        float_columns = [
            "close",
            "ma5",
            "ma20",
            "ma60",
            "avg_volume_20",
            "high_60d",
            "return_1d",
            "volatility_20",
        ]
        for column in float_columns:
            df[column] = pd.to_numeric(df[column], errors="coerce").fillna(0.0).astype(float)
        df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0).astype("int64")
        return df[FACTOR_COLUMNS].reset_index(drop=True)
