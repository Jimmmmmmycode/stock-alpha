from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app.api.common import success_response
from app.db.clickhouse import ClickHouseRepository, validate_symbol

router = APIRouter(prefix="/stocks", tags=["stocks"])


def _build_conditions(
    *,
    symbol_expr: str,
    name_expr: str,
    industry_expr: str,
    market_expr: str,
    market: str | None,
    keyword: str | None,
) -> tuple[list[str], dict[str, object]]:
    conditions: list[str] = []
    parameters: dict[str, object] = {}

    if market:
        conditions.append(f"{market_expr} = %(market)s")
        parameters["market"] = market
    if keyword:
        cleaned_keyword = keyword.strip()
        if cleaned_keyword:
            conditions.append(
                "("
                f"positionCaseInsensitiveUTF8({symbol_expr}, %(keyword)s) > 0 "
                f"OR positionCaseInsensitiveUTF8({name_expr}, %(keyword)s) > 0 "
                f"OR positionCaseInsensitiveUTF8({industry_expr}, %(keyword)s) > 0"
                ")"
            )
            parameters["keyword"] = cleaned_keyword
    return conditions, parameters


@router.get("")
def list_stocks(
    limit: int = Query(default=100, ge=1, le=2000),
    offset: int = Query(default=0, ge=0, le=20000),
    market: str | None = Query(default=None),
    keyword: str | None = Query(default=None, max_length=50),
) -> dict:
    repo = ClickHouseRepository()
    conditions, parameters = _build_conditions(
        symbol_expr="s.symbol",
        name_expr="ifNull(i.name, '')",
        industry_expr="ifNull(i.industry, '')",
        market_expr="ifNull(i.market, '')",
        market=market,
        keyword=keyword,
    )
    parameters.update({"limit": limit, "offset": offset})
    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""

    from_sql = """
        FROM
        (
            SELECT DISTINCT symbol
            FROM stock_daily
        ) AS s
        LEFT JOIN stock_info AS i ON s.symbol = i.symbol
    """

    count_sql = f"SELECT count(){from_sql}{where_clause}"
    total = int(repo.query_scalar(count_sql, parameters=parameters) or 0)
    updated_at = repo.query_scalar("SELECT max(created_at) FROM stock_daily")

    sql = f"""
        SELECT
            s.symbol AS symbol,
            ifNull(i.name, '') AS name,
            ifNull(i.industry, '') AS industry,
            ifNull(i.market, '') AS market,
            i.updated_at AS updated_at
        {from_sql}
        {where_clause}
        ORDER BY market, symbol
        LIMIT %(limit)s OFFSET %(offset)s
    """

    df = repo.query_df(sql, parameters=parameters)
    return success_response(
        {
            "count": len(df.index),
            "total": total,
            "limit": limit,
            "offset": offset,
            "updated_at": updated_at,
            "items": df.to_dict(orient="records"),
        }
    )


@router.get("/universe")
def list_stock_universe(
    limit: int = Query(default=100, ge=1, le=2000),
    offset: int = Query(default=0, ge=0, le=20000),
    market: str | None = Query(default=None),
    keyword: str | None = Query(default=None, max_length=50),
) -> dict:
    repo = ClickHouseRepository()
    conditions, parameters = _build_conditions(
        symbol_expr="symbol",
        name_expr="name",
        industry_expr="industry",
        market_expr="market",
        market=market,
        keyword=keyword,
    )
    parameters.update({"limit": limit, "offset": offset})
    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""

    count_sql = f"SELECT count() FROM stock_info{where_clause}"
    total = int(repo.query_scalar(count_sql, parameters=parameters) or 0)
    updated_at = repo.query_scalar("SELECT max(updated_at) FROM stock_info")

    sql = f"""
        SELECT symbol, name, industry, market, updated_at
        FROM stock_info
        {where_clause}
        ORDER BY market, symbol
        LIMIT %(limit)s OFFSET %(offset)s
    """

    df = repo.query_df(sql, parameters=parameters)
    return success_response(
        {
            "count": len(df.index),
            "total": total,
            "limit": limit,
            "offset": offset,
            "updated_at": updated_at,
            "items": df.to_dict(orient="records"),
        }
    )


@router.get("/{symbol}/daily")
def get_stock_daily(
    symbol: str,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=3000),
) -> dict:
    try:
        symbol = validate_symbol(symbol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    repo = ClickHouseRepository()
    conditions = ["symbol = %(symbol)s"]
    parameters: dict[str, object] = {"symbol": symbol, "limit": limit}

    if start_date:
        conditions.append("trade_date >= %(start_date)s")
        parameters["start_date"] = start_date
    if end_date:
        conditions.append("trade_date <= %(end_date)s")
        parameters["end_date"] = end_date

    sql = f"""
        SELECT trade_date, symbol, open, high, low, close, volume, amount, created_at
        FROM stock_daily
        WHERE {' AND '.join(conditions)}
        ORDER BY trade_date DESC
        LIMIT %(limit)s
    """
    df = repo.query_df(sql, parameters=parameters)
    records = df.sort_values("trade_date").to_dict(orient="records") if not df.empty else []
    return success_response({"symbol": symbol, "count": len(records), "items": records})
