from __future__ import annotations

from app.data.loader import StockDataLoader


class DummyRepo:
    pass


class DummyAkshareClient:
    pass


class DummyFactorCalculator:
    pass


def test_stock_data_loader_initializes_with_slots_safe_settings() -> None:
    loader = StockDataLoader(
        repo=DummyRepo(),
        ak_client=DummyAkshareClient(),
        factor_calculator=DummyFactorCalculator(),
    )

    assert loader.settings is not None
