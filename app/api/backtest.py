from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app.api.common import success_response
from app.backtest.engine import BacktestEngine

router = APIRouter(prefix="/backtest", tags=["backtest"])


@router.get("/{strategy_name}")
def run_backtest(
    strategy_name: str,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
) -> dict:
    engine = BacktestEngine()
    try:
        result = engine.run(strategy_name=strategy_name, start_date=start_date, end_date=end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return success_response(result)
