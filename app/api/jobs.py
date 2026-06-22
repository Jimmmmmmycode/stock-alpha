from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.common import success_response
from app.config import get_settings
from app.jobs.admin import init_clickhouse_schema, refresh_stock_universe, run_history_load
from app.jobs.daily_update import run_daily_update
from app.jobs.task_center import get_job_task_manager

router = APIRouter(prefix="/jobs", tags=["jobs"])


class HistoryLoadRequest(BaseModel):
    symbols: list[str] | None = Field(default=None)
    start_date: date | None = Field(default=None)
    end_date: date | None = Field(default=None)
    full_reload: bool = Field(default=False)
    refresh_stock_info: bool = Field(default=False)


class DefaultPoolLoadRequest(BaseModel):
    start_date: date | None = Field(default=None)
    end_date: date | None = Field(default=None)
    full_reload: bool = Field(default=False)
    refresh_stock_info: bool = Field(default=False)


@router.post("/update-daily")
def update_daily(request: HistoryLoadRequest) -> dict:
    result = run_daily_update(
        symbols=request.symbols,
        start_date=request.start_date,
        end_date=request.end_date,
        full_reload=request.full_reload,
        refresh_stock_info=request.refresh_stock_info,
    )
    return success_response(result)


@router.post("/init-clickhouse")
def init_clickhouse() -> dict:
    result = init_clickhouse_schema()
    return success_response(result, message="clickhouse schema initialized")


@router.post("/load-history")
def load_history(request: HistoryLoadRequest) -> dict:
    result = run_history_load(
        symbols=request.symbols,
        start_date=request.start_date,
        end_date=request.end_date,
        full_reload=request.full_reload,
        refresh_stock_info=request.refresh_stock_info,
    )
    return success_response(result, message="history load completed")


@router.post("/refresh-stock-universe")
def refresh_universe() -> dict:
    result = refresh_stock_universe()
    return success_response(result, message="stock universe refreshed")


@router.post("/tasks/init-clickhouse")
def create_init_clickhouse_task() -> dict:
    manager = get_job_task_manager()
    task = manager.submit_task(
        task_type="init_clickhouse",
        parameters={},
        handler=lambda progress_callback: init_clickhouse_schema(progress_callback=progress_callback),
    )
    return success_response(task, message="init clickhouse task created")


@router.post("/tasks/load-history")
def create_load_history_task(request: HistoryLoadRequest) -> dict:
    manager = get_job_task_manager()
    parameters = {
        "symbols": request.symbols,
        "start_date": request.start_date,
        "end_date": request.end_date,
        "full_reload": request.full_reload,
        "refresh_stock_info": request.refresh_stock_info,
    }
    task = manager.submit_task(
        task_type="load_history",
        parameters=parameters,
        handler=lambda progress_callback: run_history_load(
            symbols=request.symbols,
            start_date=request.start_date,
            end_date=request.end_date,
            full_reload=request.full_reload,
            refresh_stock_info=request.refresh_stock_info,
            progress_callback=progress_callback,
        ),
    )
    return success_response(task, message="load history task created")


@router.post("/tasks/load-default-pool")
def create_load_default_pool_task(request: DefaultPoolLoadRequest) -> dict:
    settings = get_settings()
    symbols = settings.default_stock_symbols
    if not symbols:
        raise HTTPException(status_code=400, detail="DEFAULT_STOCK_SYMBOLS is empty")

    manager = get_job_task_manager()
    parameters = {
        "symbols": symbols,
        "start_date": request.start_date,
        "end_date": request.end_date,
        "full_reload": request.full_reload,
        "refresh_stock_info": request.refresh_stock_info,
        "pool_name": "default_stock_symbols",
    }
    task = manager.submit_task(
        task_type="load_default_pool",
        parameters=parameters,
        handler=lambda progress_callback: run_history_load(
            symbols=symbols,
            start_date=request.start_date,
            end_date=request.end_date,
            full_reload=request.full_reload,
            refresh_stock_info=request.refresh_stock_info,
            progress_callback=progress_callback,
        ),
    )
    return success_response(task, message="default pool load task created")


@router.post("/tasks/refresh-stock-universe")
def create_refresh_stock_universe_task() -> dict:
    manager = get_job_task_manager()
    task = manager.submit_task(
        task_type="refresh_stock_universe",
        parameters={},
        handler=lambda progress_callback: refresh_stock_universe(progress_callback=progress_callback),
    )
    return success_response(task, message="stock universe refresh task created")


@router.get("/tasks")
def list_tasks(limit: int = Query(default=20, ge=1, le=100)) -> dict:
    manager = get_job_task_manager()
    tasks = manager.list_tasks(limit=limit)
    return success_response({"count": len(tasks), "items": tasks})


@router.get("/tasks/{task_id}")
def get_task(task_id: str) -> dict:
    manager = get_job_task_manager()
    task = manager.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    return success_response(task)
