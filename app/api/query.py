from __future__ import annotations

import re
from datetime import date

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.common import success_response
from app.db.clickhouse import ClickHouseRepository, validate_strategy_name, validate_symbol

router = APIRouter(prefix="/query", tags=["query"])

SQL_MAX_LIMIT = 1000
QUERY_MAX_LIMIT = 2000
DISALLOWED_SQL_PATTERN = re.compile(
    r"\b(INSERT|ALTER|DELETE|DROP|TRUNCATE|OPTIMIZE|CREATE|RENAME|ATTACH|DETACH|KILL|SYSTEM|GRANT|REVOKE|UPDATE)\b",
    re.IGNORECASE,
)

DAILY_ORDER_BY_MAP = {
    "trade_date": "d.trade_date",
    "symbol": "d.symbol",
    "open": "d.open",
    "high": "d.high",
    "low": "d.low",
    "close": "d.close",
    "volume": "d.volume",
    "amount": "d.amount",
}
FACTOR_ORDER_BY_MAP = {
    "trade_date": "f.trade_date",
    "symbol": "f.symbol",
    "close": "f.close",
    "volume": "f.volume",
    "ma5": "f.ma5",
    "ma20": "f.ma20",
    "ma60": "f.ma60",
    "avg_volume_20": "f.avg_volume_20",
    "high_60d": "f.high_60d",
    "return_1d": "f.return_1d",
    "volatility_20": "f.volatility_20",
    "volume_ratio": "volume_ratio",
}
SIGNAL_ORDER_BY_MAP = {
    "trade_date": "s.trade_date",
    "symbol": "s.symbol",
    "strategy_name": "s.strategy_name",
    "score": "s.score",
    "created_at": "s.created_at",
}


class SqlQueryRequest(BaseModel):
    sql: str = Field(min_length=1)
    limit: int = Field(default=200, ge=1, le=SQL_MAX_LIMIT)


@router.get("/daily")
def query_daily(
    symbol: str | None = Query(default=None),
    symbols: str | None = Query(default=None),
    market: str | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    min_close: float | None = Query(default=None),
    max_close: float | None = Query(default=None),
    min_volume: int | None = Query(default=None),
    max_volume: int | None = Query(default=None),
    min_amount: float | None = Query(default=None),
    max_amount: float | None = Query(default=None),
    order_by: str = Query(default="trade_date"),
    order_dir: str = Query(default="desc"),
    limit: int = Query(default=200, ge=1, le=QUERY_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> dict:
    repo = ClickHouseRepository()
    symbol_list = _parse_symbols(symbol=symbol, symbols=symbols)
    order_by_sql = _resolve_order_by(order_by, DAILY_ORDER_BY_MAP)
    order_dir_sql = _resolve_order_dir(order_dir)

    conditions = ["1 = 1"]
    parameters: dict[str, object] = {"limit": limit, "offset": offset}

    if symbol_list:
        if len(symbol_list) == 1:
            conditions.append("d.symbol = %(symbol)s")
            parameters["symbol"] = symbol_list[0]
        else:
            conditions.append("d.symbol IN %(symbols)s")
            parameters["symbols"] = tuple(symbol_list)
    if market:
        conditions.append("i.market = %(market)s")
        parameters["market"] = market.strip().upper()
    if start_date:
        conditions.append("d.trade_date >= %(start_date)s")
        parameters["start_date"] = start_date
    if end_date:
        conditions.append("d.trade_date <= %(end_date)s")
        parameters["end_date"] = end_date
    if min_close is not None:
        conditions.append("d.close >= %(min_close)s")
        parameters["min_close"] = min_close
    if max_close is not None:
        conditions.append("d.close <= %(max_close)s")
        parameters["max_close"] = max_close
    if min_volume is not None:
        conditions.append("d.volume >= %(min_volume)s")
        parameters["min_volume"] = min_volume
    if max_volume is not None:
        conditions.append("d.volume <= %(max_volume)s")
        parameters["max_volume"] = max_volume
    if min_amount is not None:
        conditions.append("d.amount >= %(min_amount)s")
        parameters["min_amount"] = min_amount
    if max_amount is not None:
        conditions.append("d.amount <= %(max_amount)s")
        parameters["max_amount"] = max_amount

    where_clause = " AND ".join(conditions)
    sql = f"""
        SELECT
            d.trade_date,
            d.symbol,
            i.name,
            i.market,
            i.industry,
            d.open,
            d.high,
            d.low,
            d.close,
            d.volume,
            d.amount,
            d.created_at
        FROM stock_daily d
        LEFT JOIN stock_info i ON d.symbol = i.symbol
        WHERE {where_clause}
        ORDER BY {order_by_sql} {order_dir_sql}, d.symbol ASC
        LIMIT %(limit)s OFFSET %(offset)s
    """
    count_sql = f"""
        SELECT count()
        FROM stock_daily d
        LEFT JOIN stock_info i ON d.symbol = i.symbol
        WHERE {where_clause}
    """
    df = repo.query_df(sql, parameters=parameters)
    total = repo.query_scalar(count_sql, parameters={k: v for k, v in parameters.items() if k not in {"limit", "offset"}})
    return success_response(
        {
            "count": len(df.index),
            "total": int(total or 0),
            "items": df.to_dict(orient="records"),
        }
    )


@router.get("/factors")
def query_factors(
    symbol: str | None = Query(default=None),
    symbols: str | None = Query(default=None),
    market: str | None = Query(default=None),
    trade_date: date | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    min_close: float | None = Query(default=None),
    max_close: float | None = Query(default=None),
    min_volume: int | None = Query(default=None),
    min_return_1d: float | None = Query(default=None),
    max_return_1d: float | None = Query(default=None),
    max_volatility_20: float | None = Query(default=None),
    min_volume_ratio: float | None = Query(default=None),
    close_above_ma20: bool = Query(default=False),
    ma20_above_ma60: bool = Query(default=False),
    breakout_ready: bool = Query(default=False),
    order_by: str = Query(default="trade_date"),
    order_dir: str = Query(default="desc"),
    limit: int = Query(default=200, ge=1, le=QUERY_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> dict:
    repo = ClickHouseRepository()
    symbol_list = _parse_symbols(symbol=symbol, symbols=symbols)
    order_by_sql = _resolve_order_by(order_by, FACTOR_ORDER_BY_MAP)
    order_dir_sql = _resolve_order_dir(order_dir)

    conditions = ["1 = 1"]
    parameters: dict[str, object] = {"limit": limit, "offset": offset}
    volume_ratio_expr = "if(f.avg_volume_20 > 0, f.volume / f.avg_volume_20, 0)"

    if symbol_list:
        if len(symbol_list) == 1:
            conditions.append("f.symbol = %(symbol)s")
            parameters["symbol"] = symbol_list[0]
        else:
            conditions.append("f.symbol IN %(symbols)s")
            parameters["symbols"] = tuple(symbol_list)
    if market:
        conditions.append("i.market = %(market)s")
        parameters["market"] = market.strip().upper()
    if trade_date:
        conditions.append("f.trade_date = %(trade_date)s")
        parameters["trade_date"] = trade_date
    if start_date:
        conditions.append("f.trade_date >= %(start_date)s")
        parameters["start_date"] = start_date
    if end_date:
        conditions.append("f.trade_date <= %(end_date)s")
        parameters["end_date"] = end_date
    if min_close is not None:
        conditions.append("f.close >= %(min_close)s")
        parameters["min_close"] = min_close
    if max_close is not None:
        conditions.append("f.close <= %(max_close)s")
        parameters["max_close"] = max_close
    if min_volume is not None:
        conditions.append("f.volume >= %(min_volume)s")
        parameters["min_volume"] = min_volume
    if min_return_1d is not None:
        conditions.append("f.return_1d >= %(min_return_1d)s")
        parameters["min_return_1d"] = min_return_1d
    if max_return_1d is not None:
        conditions.append("f.return_1d <= %(max_return_1d)s")
        parameters["max_return_1d"] = max_return_1d
    if max_volatility_20 is not None:
        conditions.append("f.volatility_20 <= %(max_volatility_20)s")
        parameters["max_volatility_20"] = max_volatility_20
    if min_volume_ratio is not None:
        conditions.append(f"{volume_ratio_expr} >= %(min_volume_ratio)s")
        parameters["min_volume_ratio"] = min_volume_ratio
    if close_above_ma20:
        conditions.append("f.close > f.ma20")
    if ma20_above_ma60:
        conditions.append("f.ma20 > f.ma60")
    if breakout_ready:
        conditions.append("f.close >= f.high_60d")
        conditions.append(f"{volume_ratio_expr} >= 2")
        conditions.append("f.close > f.ma20")

    where_clause = " AND ".join(conditions)
    sql = f"""
        SELECT
            f.trade_date,
            f.symbol,
            i.name,
            i.market,
            i.industry,
            f.close,
            f.volume,
            f.ma5,
            f.ma20,
            f.ma60,
            f.avg_volume_20,
            f.high_60d,
            f.return_1d,
            f.volatility_20,
            {volume_ratio_expr} AS volume_ratio
        FROM stock_factor_daily f
        LEFT JOIN stock_info i ON f.symbol = i.symbol
        WHERE {where_clause}
        ORDER BY {order_by_sql} {order_dir_sql}, f.symbol ASC
        LIMIT %(limit)s OFFSET %(offset)s
    """
    count_sql = f"""
        SELECT count()
        FROM stock_factor_daily f
        LEFT JOIN stock_info i ON f.symbol = i.symbol
        WHERE {where_clause}
    """
    df = repo.query_df(sql, parameters=parameters)
    total = repo.query_scalar(count_sql, parameters={k: v for k, v in parameters.items() if k not in {"limit", "offset"}})
    return success_response(
        {
            "count": len(df.index),
            "total": int(total or 0),
            "items": df.to_dict(orient="records"),
        }
    )


@router.get("/signals")
def query_signals(
    symbol: str | None = Query(default=None),
    symbols: str | None = Query(default=None),
    market: str | None = Query(default=None),
    trade_date: date | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    strategy_name: str | None = Query(default=None),
    signal: int | None = Query(default=1, ge=0, le=1),
    min_score: float | None = Query(default=None),
    max_score: float | None = Query(default=None),
    order_by: str = Query(default="score"),
    order_dir: str = Query(default="desc"),
    limit: int = Query(default=200, ge=1, le=QUERY_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
) -> dict:
    repo = ClickHouseRepository()
    symbol_list = _parse_symbols(symbol=symbol, symbols=symbols)
    order_by_sql = _resolve_order_by(order_by, SIGNAL_ORDER_BY_MAP)
    order_dir_sql = _resolve_order_dir(order_dir)

    conditions = ["1 = 1"]
    parameters: dict[str, object] = {"limit": limit, "offset": offset}

    if symbol_list:
        if len(symbol_list) == 1:
            conditions.append("s.symbol = %(symbol)s")
            parameters["symbol"] = symbol_list[0]
        else:
            conditions.append("s.symbol IN %(symbols)s")
            parameters["symbols"] = tuple(symbol_list)
    if market:
        conditions.append("i.market = %(market)s")
        parameters["market"] = market.strip().upper()
    if trade_date:
        conditions.append("s.trade_date = %(trade_date)s")
        parameters["trade_date"] = trade_date
    if start_date:
        conditions.append("s.trade_date >= %(start_date)s")
        parameters["start_date"] = start_date
    if end_date:
        conditions.append("s.trade_date <= %(end_date)s")
        parameters["end_date"] = end_date
    if strategy_name:
        validated_strategy_name = validate_strategy_name(strategy_name)
        conditions.append("s.strategy_name = %(strategy_name)s")
        parameters["strategy_name"] = validated_strategy_name
    if signal is not None:
        conditions.append("s.signal = %(signal)s")
        parameters["signal"] = signal
    if min_score is not None:
        conditions.append("s.score >= %(min_score)s")
        parameters["min_score"] = min_score
    if max_score is not None:
        conditions.append("s.score <= %(max_score)s")
        parameters["max_score"] = max_score

    where_clause = " AND ".join(conditions)
    sql = f"""
        SELECT
            s.trade_date,
            s.symbol,
            i.name,
            i.market,
            i.industry,
            s.strategy_name,
            s.signal,
            s.reason,
            s.score,
            s.created_at
        FROM stock_signal_daily s
        LEFT JOIN stock_info i ON s.symbol = i.symbol
        WHERE {where_clause}
        ORDER BY {order_by_sql} {order_dir_sql}, s.symbol ASC
        LIMIT %(limit)s OFFSET %(offset)s
    """
    count_sql = f"""
        SELECT count()
        FROM stock_signal_daily s
        LEFT JOIN stock_info i ON s.symbol = i.symbol
        WHERE {where_clause}
    """
    df = repo.query_df(sql, parameters=parameters)
    total = repo.query_scalar(count_sql, parameters={k: v for k, v in parameters.items() if k not in {"limit", "offset"}})
    return success_response(
        {
            "count": len(df.index),
            "total": int(total or 0),
            "items": df.to_dict(orient="records"),
        }
    )


@router.post("/sql")
def run_read_only_sql(request: SqlQueryRequest) -> dict:
    repo = ClickHouseRepository()
    safe_sql = validate_read_only_sql(request.sql)
    wrapped_sql = f"SELECT * FROM ({safe_sql}) AS query_result LIMIT %(limit)s"
    df = repo.query_df(wrapped_sql, parameters={"limit": request.limit})
    return success_response(
        {
            "columns": df.columns.tolist(),
            "count": len(df.index),
            "limit": request.limit,
            "items": df.to_dict(orient="records"),
            "executed_sql": wrapped_sql,
        }
    )


def validate_read_only_sql(sql: str) -> str:
    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="sql is required")
    if ";" in cleaned:
        raise HTTPException(status_code=400, detail="multiple statements are not allowed")
    if not cleaned.upper().startswith(("SELECT", "WITH")):
        raise HTTPException(status_code=400, detail="only read-only SELECT or WITH queries are allowed")
    if DISALLOWED_SQL_PATTERN.search(cleaned):
        raise HTTPException(status_code=400, detail="only read-only SELECT or WITH queries are allowed")
    return cleaned


def _parse_symbols(symbol: str | None, symbols: str | None) -> list[str]:
    items: list[str] = []
    if symbol:
        items.append(validate_symbol(symbol))
    if symbols:
        items.extend(validate_symbol(item) for item in symbols.split(",") if item.strip())
    return sorted(set(items))


def _resolve_order_by(order_by: str, allowed_fields: dict[str, str]) -> str:
    resolved = allowed_fields.get(order_by.strip().lower())
    if not resolved:
        raise HTTPException(
            status_code=400,
            detail=f"invalid order_by, allowed values: {', '.join(sorted(allowed_fields))}",
        )
    return resolved


def _resolve_order_dir(order_dir: str) -> str:
    cleaned = order_dir.strip().lower()
    if cleaned not in {"asc", "desc"}:
        raise HTTPException(status_code=400, detail="invalid order_dir, allowed values: asc, desc")
    return cleaned.upper()
