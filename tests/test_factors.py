from __future__ import annotations

from datetime import datetime

import pandas as pd

from app.factors.calculator import FactorCalculator


def test_factor_calculator_builds_expected_columns() -> None:
    dates = pd.date_range("2024-01-01", periods=80, freq="B")
    daily_df = pd.DataFrame(
        {
            "trade_date": dates.date,
            "symbol": ["000001"] * 80,
            "open": [float(i) for i in range(1, 81)],
            "high": [float(i + 1) for i in range(1, 81)],
            "low": [float(i - 0.5) for i in range(1, 81)],
            "close": [float(i) for i in range(1, 81)],
            "volume": [1000 + i for i in range(80)],
            "amount": [10000.0 + i for i in range(80)],
            "created_at": [datetime(2024, 1, 1)] * 80,
        }
    )

    result = FactorCalculator().calculate(daily_df)

    assert len(result.index) == 80
    assert result.loc[4, "ma5"] == 3.0
    assert result.loc[19, "ma20"] == 10.5
    assert result.loc[60, "high_60d"] == 61.0
    assert result.loc[0, "return_1d"] == 0.0


def test_factor_calculator_fills_missing_windows_with_zero() -> None:
    daily_df = pd.DataFrame(
        {
            "trade_date": pd.date_range("2024-01-01", periods=3, freq="B").date,
            "symbol": ["000001"] * 3,
            "open": [1.0, 2.0, 3.0],
            "high": [1.1, 2.1, 3.1],
            "low": [0.9, 1.9, 2.9],
            "close": [1.0, 2.0, 3.0],
            "volume": [100, 200, 300],
            "amount": [1000.0, 2000.0, 3000.0],
            "created_at": [datetime(2024, 1, 1)] * 3,
        }
    )

    result = FactorCalculator().calculate(daily_df)
    assert result.loc[0, "ma5"] == 0.0
    assert result.loc[0, "high_60d"] == 0.0
