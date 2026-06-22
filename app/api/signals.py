from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app.api.common import success_response
from app.db.clickhouse import ClickHouseRepository, validate_strategy_name

router = APIRouter(prefix="/signals", tags=["signals"])


@router.get("/today")
def get_today_signals(
    strategy_name: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
) -> dict:
    repo = ClickHouseRepository()
    latest_date = repo.get_latest_signal_date(date.today())
    if latest_date is None:
        return success_response({"trade_date": None, "count": 0, "items": []}, message="no signals found")

    return _get_signals_by_date(repo=repo, trade_date=latest_date, strategy_name=strategy_name, limit=limit)


@router.get("/{trade_date}")
def get_signals_by_date(
    trade_date: date,
    strategy_name: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=2000),
) -> dict:
    repo = ClickHouseRepository()
    return _get_signals_by_date(repo=repo, trade_date=trade_date, strategy_name=strategy_name, limit=limit)


def _get_signals_by_date(
    repo: ClickHouseRepository,
    trade_date: date,
    strategy_name: str | None,
    limit: int,
) -> dict:
    conditions = ["trade_date = %(trade_date)s"]
    parameters: dict[str, object] = {"trade_date": trade_date, "limit": limit}

    if strategy_name:
        try:
            strategy_name = validate_strategy_name(strategy_name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        conditions.append("strategy_name = %(strategy_name)s")
        parameters["strategy_name"] = strategy_name

    sql = f"""
        SELECT trade_date, symbol, strategy_name, signal, reason, score, created_at
        FROM stock_signal_daily
        WHERE {' AND '.join(conditions)}
        ORDER BY score DESC, symbol
        LIMIT %(limit)s
    """
    df = repo.query_df(sql, parameters=parameters)
    return success_response(
        {
            "trade_date": trade_date,
            "count": len(df.index),
            "items": df.to_dict(orient="records"),
        }
    )
