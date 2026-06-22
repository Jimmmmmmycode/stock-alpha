from __future__ import annotations

from datetime import datetime

import pandas as pd

from app.api import stocks as stocks_api
from app.data import akshare_client
from app.data.loader import StockDataLoader


def test_akshare_client_get_stock_universe_merges_official_details(monkeypatch) -> None:
    cache_cleared = []

    def fake_all_stocks():
        return pd.DataFrame(
            [
                {"code": "600000", "name": "浦发银行"},
                {"code": "000001", "name": "平安银行"},
                {"code": "430001", "name": "北交一号"},
            ]
        )

    fake_all_stocks.cache_clear = lambda: cache_cleared.append("all")  # type: ignore[attr-defined]

    def fake_sh(symbol: str):
        return pd.DataFrame([{"证券代码": "600000", "证券简称": "浦发银行"}])

    fake_sh.cache_clear = lambda: cache_cleared.append("sh")  # type: ignore[attr-defined]

    def fake_sz(symbol: str):
        return pd.DataFrame(
            [{"A股代码": "000001", "A股简称": "平安银行", "所属行业": "银行"}]
        )

    fake_sz.cache_clear = lambda: cache_cleared.append("sz")  # type: ignore[attr-defined]

    def fake_bj():
        return pd.DataFrame(
            [{"证券代码": "430001", "证券简称": "北交一号", "所属行业": "高端制造"}]
        )

    fake_bj.cache_clear = lambda: cache_cleared.append("bj")  # type: ignore[attr-defined]

    monkeypatch.setattr(akshare_client.ak, "stock_info_a_code_name", fake_all_stocks)
    monkeypatch.setattr(akshare_client.ak, "stock_info_sh_name_code", fake_sh)
    monkeypatch.setattr(akshare_client.ak, "stock_info_sz_name_code", fake_sz)
    monkeypatch.setattr(akshare_client.ak, "stock_info_bj_name_code", fake_bj)

    client = akshare_client.AkshareClient()
    result = client.get_stock_universe()

    assert set(result["symbol"].tolist()) == {"600000", "000001", "430001"}
    result_by_symbol = result.set_index("symbol").to_dict(orient="index")
    assert result_by_symbol["600000"]["market"] == "SH"
    assert result_by_symbol["000001"]["industry"] == "银行"
    assert result_by_symbol["430001"]["market"] == "BJ"
    assert {"all", "sh", "sz", "bj"}.issubset(set(cache_cleared))


def test_stock_data_loader_refresh_stock_universe_replaces_cache() -> None:
    inserted = {}

    class DummyRepo:
        def truncate_table(self, table: str) -> None:
            inserted["truncated"] = table

        def insert_df(self, table: str, df: pd.DataFrame) -> int:
            inserted["table"] = table
            inserted["rows"] = df.to_dict(orient="records")
            return len(df.index)

    class DummyAkshareClient:
        def get_stock_universe(self) -> pd.DataFrame:
            return pd.DataFrame(
                [
                    {
                        "symbol": "000001",
                        "name": "平安银行",
                        "industry": "银行",
                        "market": "SZ",
                        "updated_at": datetime(2026, 6, 22, 9, 30, 0),
                    }
                ]
            )

    loader = StockDataLoader(repo=DummyRepo(), ak_client=DummyAkshareClient(), factor_calculator=object())
    result = loader.refresh_stock_universe()

    assert inserted["truncated"] == "stock_info"
    assert inserted["table"] == "stock_info"
    assert result["stock_count"] == 1
    assert result["markets"] == ["SZ"]


def test_list_stock_universe_returns_total_and_metadata(monkeypatch) -> None:
    captured = {}

    class DummyRepo:
        def query_scalar(self, sql, parameters=None, settings=None):
            captured.setdefault("scalar_calls", []).append((sql, parameters))
            if "count()" in sql:
                return 2
            return datetime(2026, 6, 22, 10, 0, 0)

        def query_df(self, sql, parameters=None, settings=None):
            captured["query"] = (sql, parameters)
            return pd.DataFrame(
                [
                    {
                        "symbol": "600519",
                        "name": "贵州茅台",
                        "industry": "酿酒行业",
                        "market": "SH",
                        "updated_at": datetime(2026, 6, 22, 10, 0, 0),
                    }
                ]
            )

    monkeypatch.setattr(stocks_api, "ClickHouseRepository", DummyRepo)

    response = stocks_api.list_stock_universe(limit=20, offset=40, market="SH", keyword="茅台")
    data = response["data"]

    assert data["total"] == 2
    assert data["limit"] == 20
    assert data["offset"] == 40
    assert data["count"] == 1
    assert data["items"][0]["symbol"] == "600519"
    assert captured["query"][1]["keyword"] == "茅台"


def test_list_stocks_reads_only_imported_symbols(monkeypatch) -> None:
    captured = {}

    class DummyRepo:
        def query_scalar(self, sql, parameters=None, settings=None):
            captured.setdefault("scalar_calls", []).append((sql, parameters))
            if "count()" in sql:
                return 1
            return datetime(2026, 6, 22, 10, 5, 0)

        def query_df(self, sql, parameters=None, settings=None):
            captured["query"] = (sql, parameters)
            return pd.DataFrame(
                [
                    {
                        "symbol": "000001",
                        "name": "平安银行",
                        "industry": "银行",
                        "market": "SZ",
                        "updated_at": datetime(2026, 6, 22, 10, 0, 0),
                    }
                ]
            )

    monkeypatch.setattr(stocks_api, "ClickHouseRepository", DummyRepo)

    response = stocks_api.list_stocks(limit=20, offset=0, market="SZ", keyword="平安")
    data = response["data"]

    assert data["count"] == 1
    assert data["items"][0]["symbol"] == "000001"
    assert "FROM stock_daily" in captured["query"][0]
