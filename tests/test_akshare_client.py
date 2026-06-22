from __future__ import annotations

import os

import pandas as pd

from app.config import get_settings
from app.data.akshare_client import AkshareClient


def test_run_with_retry_disables_proxy_after_proxy_error(monkeypatch) -> None:
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7890")
    get_settings.cache_clear()

    client = AkshareClient()
    monkeypatch.setattr(client.settings, "akshare_max_retries", 2)
    monkeypatch.setattr(client.settings, "akshare_retry_delay_seconds", 0)

    seen_proxy_values: list[str | None] = []

    def fake_fetch() -> str:
        seen_proxy_values.append(os.environ.get("HTTPS_PROXY"))
        if len(seen_proxy_values) == 1:
            raise RuntimeError("ProxyError('Unable to connect to proxy')")
        return "ok"

    result = client._run_with_retry("test fetch", fake_fetch)

    assert result == "ok"
    assert seen_proxy_values == ["http://127.0.0.1:7890", None]
    assert os.environ.get("HTTPS_PROXY") == "http://127.0.0.1:7890"


def test_get_daily_history_falls_back_to_sina(monkeypatch) -> None:
    get_settings.cache_clear()
    client = AkshareClient()

    def fail_eastmoney(*args, **kwargs):
        raise RuntimeError("eastmoney disconnected")

    def fake_sina(*args, **kwargs):
        return pd.DataFrame(
            {
                "date": ["2024-01-02", "2024-01-03"],
                "open": [10.0, 10.2],
                "high": [10.5, 10.6],
                "low": [9.8, 10.1],
                "close": [10.3, 10.4],
                "volume": [1000, 1200],
                "amount": [100000.0, 120000.0],
            }
        )

    monkeypatch.setattr(client, "_fetch_daily_history_from_eastmoney", fail_eastmoney)
    monkeypatch.setattr(client, "_fetch_daily_history_from_sina", fake_sina)

    result = client.get_daily_history(symbol="000333")

    assert result["symbol"].tolist() == ["000333", "000333"]
    assert result["close"].tolist() == [10.3, 10.4]
    assert result["volume"].tolist() == [1000, 1200]
