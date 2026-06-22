from __future__ import annotations

import pandas as pd

from app.strategies import build_strategy_signals
from app.strategies.breakout import STRATEGY_NAME as BREAKOUT
from app.strategies.trend import STRATEGY_NAME as TREND


def test_build_strategy_signals_returns_expected_records() -> None:
    factor_df = pd.DataFrame(
        [
            {
                "trade_date": "2024-01-02",
                "symbol": "000001",
                "close": 12.0,
                "volume": 2500,
                "ma5": 11.0,
                "ma20": 10.0,
                "ma60": 9.0,
                "avg_volume_20": 1000.0,
                "high_60d": 11.5,
                "return_1d": 0.03,
                "volatility_20": 0.02,
                "updated_at": "2024-01-02 15:00:00",
            },
            {
                "trade_date": "2024-01-03",
                "symbol": "000002",
                "close": 10.5,
                "volume": 800,
                "ma5": 10.2,
                "ma20": 10.0,
                "ma60": 9.8,
                "avg_volume_20": 900.0,
                "high_60d": 12.0,
                "return_1d": 0.01,
                "volatility_20": 0.03,
                "updated_at": "2024-01-03 15:00:00",
            },
        ]
    )

    result = build_strategy_signals(factor_df)
    strategies = set(result["strategy_name"].tolist())

    assert BREAKOUT in strategies
    assert TREND in strategies
    assert set(result["signal"].tolist()) == {1}
