from __future__ import annotations

import os
import time
from contextlib import contextmanager
from datetime import date, datetime
from typing import Callable, TypeVar

import akshare as ak
import pandas as pd

from app.config import get_settings

DAILY_COLUMNS = [
    "trade_date",
    "symbol",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "amount",
    "created_at",
]

INFO_COLUMNS = ["symbol", "name", "industry", "market", "updated_at"]
PROXY_ENV_KEYS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)
NO_PROXY_ENV_KEYS = ("NO_PROXY", "no_proxy")
T = TypeVar("T")


def resolve_market(symbol: str) -> str:
    if symbol.startswith(("600", "601", "603", "605", "688", "689", "900")):
        return "SH"
    if symbol.startswith(("000", "001", "002", "003", "200", "300", "301")):
        return "SZ"
    if symbol.startswith(("430", "440", "830", "831", "832", "833", "834", "835", "836", "837", "838", "839", "870", "871", "872", "873", "874", "875", "876", "877", "878", "879")):
        return "BJ"
    return "A"


def _format_ak_date(value: date | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y%m%d")


class AkshareClient:
    def __init__(self) -> None:
        self.settings = get_settings()

    def get_stock_universe(self) -> pd.DataFrame:
        self._clear_stock_universe_caches()
        base_df = self._fetch_base_stock_universe()
        detail_frames = self._fetch_stock_universe_details()
        now = datetime.now().replace(microsecond=0)

        if detail_frames:
            detail_df = pd.concat(detail_frames, ignore_index=True)
            detail_df = detail_df.drop_duplicates(subset=["symbol"], keep="last")
            merged_df = base_df.merge(
                detail_df[["symbol", "name", "industry", "market"]],
                on="symbol",
                how="left",
                suffixes=("_base", ""),
            )
            merged_df["name"] = merged_df["name"].fillna(merged_df["name_base"])
            merged_df["market"] = merged_df["market"].fillna(merged_df["market_base"])
            merged_df["industry"] = merged_df["industry"].fillna("")
            df = merged_df[["symbol", "name", "industry", "market"]].copy()
        else:
            df = base_df[["symbol", "name", "industry", "market"]].copy()

        df["updated_at"] = now
        df = df[INFO_COLUMNS].drop_duplicates(subset=["symbol"]).sort_values(["market", "symbol"])
        return df.reset_index(drop=True)

    def get_daily_history(
        self,
        symbol: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> pd.DataFrame:
        source_errors: list[str] = []
        sources = (
            ("eastmoney", self._fetch_daily_history_from_eastmoney),
            ("sina", self._fetch_daily_history_from_sina),
        )

        for source_name, source_fetcher in sources:
            try:
                raw = source_fetcher(symbol=symbol, start_date=start_date, end_date=end_date)
                if raw.empty:
                    return pd.DataFrame(columns=DAILY_COLUMNS)
                return self._normalize_daily_history(raw=raw, symbol=symbol, source_name=source_name)
            except Exception as exc:  # pragma: no cover - remote network path
                source_errors.append(f"{source_name}: {exc}")

        raise RuntimeError(
            f"load daily history for {symbol} failed across sources: {' | '.join(source_errors)}"
        )

    def _fetch_daily_history_from_eastmoney(
        self,
        symbol: str,
        start_date: date | None,
        end_date: date | None,
    ) -> pd.DataFrame:
        return self._run_with_retry(
            f"load daily history for {symbol} from eastmoney",
            ak.stock_zh_a_hist,
            symbol=symbol,
            period="daily",
            start_date=_format_ak_date(start_date),
            end_date=_format_ak_date(end_date),
            adjust=self.settings.akshare_adjust,
            timeout=self.settings.akshare_timeout_seconds,
        )

    def _fetch_daily_history_from_sina(
        self,
        symbol: str,
        start_date: date | None,
        end_date: date | None,
    ) -> pd.DataFrame:
        return self._run_with_retry(
            f"load daily history for {symbol} from sina",
            ak.stock_zh_a_daily,
            symbol=self._to_exchange_symbol(symbol, provider="sina"),
            start_date=_format_ak_date(start_date),
            end_date=_format_ak_date(end_date),
            adjust=self.settings.akshare_adjust,
        )

    def _normalize_daily_history(
        self,
        raw: pd.DataFrame,
        symbol: str,
        source_name: str,
    ) -> pd.DataFrame:
        if source_name == "eastmoney":
            df = raw.rename(
                columns={
                    "日期": "trade_date",
                    "开盘": "open",
                    "最高": "high",
                    "最低": "low",
                    "收盘": "close",
                    "成交量": "volume",
                    "成交额": "amount",
                }
            ).copy()
        elif source_name == "sina":
            df = raw.rename(columns={"date": "trade_date"}).copy()
        else:
            raise ValueError(f"unsupported source_name: {source_name}")

        df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
        for column in ("open", "high", "low", "close", "amount"):
            df[column] = pd.to_numeric(df[column], errors="coerce")
        df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0)
        df["volume"] = df["volume"].round().astype("int64")
        df["amount"] = df["amount"].fillna(0.0)
        df["symbol"] = symbol
        df["created_at"] = datetime.now().replace(microsecond=0)
        df = df[DAILY_COLUMNS].dropna(subset=["trade_date", "open", "high", "low", "close"])
        df = df.drop_duplicates(subset=["symbol", "trade_date"], keep="last")
        return df.sort_values("trade_date").reset_index(drop=True)

    @staticmethod
    def _to_exchange_symbol(symbol: str, provider: str) -> str:
        market = resolve_market(symbol)
        if provider == "sina":
            if market == "SH":
                return f"sh{symbol}"
            if market == "SZ":
                return f"sz{symbol}"
            if market == "BJ":
                return f"bj{symbol}"
        raise ValueError(f"unsupported provider or symbol market: provider={provider}, symbol={symbol}")

    def _fetch_base_stock_universe(self) -> pd.DataFrame:
        errors: list[str] = []

        try:
            raw = self._run_with_retry(
                "load stock universe from official exchange lists",
                ak.stock_info_a_code_name,
            )
            return self._normalize_stock_universe_code_name(raw, symbol_column="code", name_column="name")
        except Exception as exc:  # pragma: no cover - remote network path
            errors.append(f"official:{exc}")

        try:
            raw = self._run_with_retry(
                "load stock universe from eastmoney spot",
                ak.stock_zh_a_spot_em,
            )
            return self._normalize_stock_universe_code_name(raw, symbol_column="代码", name_column="名称")
        except Exception as exc:  # pragma: no cover - remote network path
            errors.append(f"eastmoney:{exc}")

        raise RuntimeError("load stock universe failed across sources: " + " | ".join(errors))

    def _fetch_stock_universe_details(self) -> list[pd.DataFrame]:
        detail_frames: list[pd.DataFrame] = []
        detail_sources = (
            (
                "load sh mainboard stock details",
                ak.stock_info_sh_name_code,
                {"symbol": "主板A股"},
                "证券代码",
                "证券简称",
                "SH",
                None,
            ),
            (
                "load sh star board stock details",
                ak.stock_info_sh_name_code,
                {"symbol": "科创板"},
                "证券代码",
                "证券简称",
                "SH",
                None,
            ),
            (
                "load sz stock details",
                ak.stock_info_sz_name_code,
                {"symbol": "A股列表"},
                "A股代码",
                "A股简称",
                "SZ",
                "所属行业",
            ),
            (
                "load bj stock details",
                ak.stock_info_bj_name_code,
                {},
                "证券代码",
                "证券简称",
                "BJ",
                "所属行业",
            ),
        )

        for action, func, kwargs, symbol_column, name_column, market, industry_column in detail_sources:
            try:
                raw = self._run_with_retry(action, func, **kwargs)
            except Exception:  # pragma: no cover - remote network path
                continue
            normalized_df = self._normalize_stock_universe_detail(
                raw=raw,
                symbol_column=symbol_column,
                name_column=name_column,
                market=market,
                industry_column=industry_column,
            )
            if not normalized_df.empty:
                detail_frames.append(normalized_df)

        return detail_frames

    def _normalize_stock_universe_code_name(
        self,
        raw: pd.DataFrame,
        symbol_column: str,
        name_column: str,
    ) -> pd.DataFrame:
        if raw.empty:
            return pd.DataFrame(columns=INFO_COLUMNS)

        df = raw.rename(columns={symbol_column: "symbol", name_column: "name"}).copy()
        df["symbol"] = df["symbol"].astype(str).str.extract(r"(\d{6})", expand=False).fillna("")
        df["name"] = df["name"].astype(str).str.strip()
        df = df[(df["symbol"] != "") & (df["name"] != "")]
        df["industry"] = ""
        df["market"] = df["symbol"].map(resolve_market)
        df["updated_at"] = datetime.now().replace(microsecond=0)
        return df[INFO_COLUMNS].drop_duplicates(subset=["symbol"]).reset_index(drop=True)

    def _normalize_stock_universe_detail(
        self,
        raw: pd.DataFrame,
        symbol_column: str,
        name_column: str,
        market: str,
        industry_column: str | None = None,
    ) -> pd.DataFrame:
        if raw.empty:
            return pd.DataFrame(columns=INFO_COLUMNS)

        df = raw.copy()
        df["symbol"] = df[symbol_column].astype(str).str.extract(r"(\d{6})", expand=False).fillna("")
        df["name"] = df[name_column].astype(str).str.strip()
        if industry_column and industry_column in df.columns:
            df["industry"] = df[industry_column].fillna("").astype(str).str.strip()
        else:
            df["industry"] = ""
        df["market"] = market
        df["updated_at"] = datetime.now().replace(microsecond=0)
        df = df[(df["symbol"] != "") & (df["name"] != "")]
        return df[INFO_COLUMNS].drop_duplicates(subset=["symbol"]).reset_index(drop=True)

    @staticmethod
    def _clear_stock_universe_caches() -> None:
        for func_name in (
            "stock_info_a_code_name",
            "stock_info_sh_name_code",
            "stock_info_sz_name_code",
            "stock_info_bj_name_code",
        ):
            func = getattr(ak, func_name, None)
            cache_clear = getattr(func, "cache_clear", None)
            if callable(cache_clear):
                cache_clear()

    def _run_with_retry(
        self,
        action: str,
        func: Callable[..., T],
        *args,
        **kwargs,
    ) -> T:
        max_retries = max(1, self.settings.akshare_max_retries)
        delay_seconds = max(0.0, self.settings.akshare_retry_delay_seconds)
        disable_proxy = self.settings.akshare_disable_proxy
        last_error: Exception | None = None

        for attempt in range(1, max_retries + 1):
            if attempt > 1:
                time.sleep(delay_seconds * (attempt - 1))

            try:
                with self._proxy_mode(disable_proxy=disable_proxy):
                    return func(*args, **kwargs)
            except Exception as exc:  # pragma: no cover - remote network path
                last_error = exc
                if self._should_disable_proxy(exc):
                    disable_proxy = True
                if not self._is_retryable_error(exc) or attempt >= max_retries:
                    break

        assert last_error is not None
        raise RuntimeError(
            f"{action} failed after {max_retries} attempts: {last_error}"
        ) from last_error

    @contextmanager
    def _proxy_mode(self, disable_proxy: bool):
        if not disable_proxy:
            yield
            return

        saved_env = {key: os.environ.get(key) for key in (*PROXY_ENV_KEYS, *NO_PROXY_ENV_KEYS)}
        try:
            for key in PROXY_ENV_KEYS:
                os.environ.pop(key, None)
            for key in NO_PROXY_ENV_KEYS:
                os.environ[key] = "*"
            yield
        finally:
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    @staticmethod
    def _should_disable_proxy(exc: Exception) -> bool:
        text = repr(exc).lower()
        return "proxyerror" in text or "unable to connect to proxy" in text

    @staticmethod
    def _is_retryable_error(exc: Exception) -> bool:
        text = repr(exc).lower()
        retryable_patterns = (
            "proxyerror",
            "max retries exceeded",
            "remotedisconnected",
            "connection aborted",
            "connection reset",
            "temporarily unavailable",
            "timed out",
            "readtimeout",
            "connecttimeout",
            "sslerror",
            "server disconnected",
            "502 bad gateway",
            "503 service unavailable",
            "504 gateway time-out",
        )
        return any(pattern in text for pattern in retryable_patterns)
