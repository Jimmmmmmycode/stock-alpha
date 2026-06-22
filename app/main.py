from __future__ import annotations

import logging
from datetime import date

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.backtest import router as backtest_router
from app.api.common import error_response, success_response
from app.config import BASE_DIR, get_settings
from app.api.jobs import router as jobs_router
from app.api.query import router as query_router
from app.api.signals import router as signals_router
from app.api.stocks import router as stocks_router
from app.db.clickhouse import ClickHouseRepository
from app.jobs.task_center import get_job_task_manager

try:
    from apscheduler.schedulers.background import BackgroundScheduler
except ModuleNotFoundError:  # pragma: no cover - depends on runtime env
    BackgroundScheduler = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)
settings = get_settings()
app = FastAPI(title="Stock Alpha", version="0.1.0")
frontend_dist_dir = BASE_DIR / "frontend" / "dist"
frontend_assets_dir = frontend_dist_dir / "assets"

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stocks_router)
app.include_router(signals_router)
app.include_router(backtest_router)
app.include_router(query_router)
app.include_router(jobs_router)

if frontend_assets_dir.exists():
    app.mount("/assets", StaticFiles(directory=frontend_assets_dir), name="frontend-assets")

scheduler: BackgroundScheduler | None = None


@app.on_event("startup")
def on_startup() -> None:
    if not settings.enable_scheduler:
        return
    if BackgroundScheduler is None:
        raise RuntimeError(
            "ENABLE_SCHEDULER=true but APScheduler is not installed. "
            "Use the project virtualenv or install requirements.txt first."
        )

    global scheduler
    scheduler = BackgroundScheduler(timezone=settings.scheduler_timezone)
    scheduler.add_job(
        _scheduled_daily_update,
        trigger="cron",
        day_of_week="mon-fri",
        hour=settings.scheduler_hour,
        minute=settings.scheduler_minute,
        id="stock-alpha-daily-update",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    scheduler.start()
    logger.info("APScheduler started")


@app.on_event("shutdown")
def on_shutdown() -> None:
    if scheduler is not None:
        scheduler.shutdown(wait=False)
    get_job_task_manager().shutdown()


@app.exception_handler(HTTPException)
async def http_exception_handler(_, exc: HTTPException) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=error_response(str(exc.detail)))


@app.exception_handler(Exception)
async def unhandled_exception_handler(_, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception", exc_info=exc)
    return JSONResponse(status_code=500, content=error_response("internal server error"))


@app.get("/")
def frontend_index():
    index_path = frontend_dist_dir / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return success_response(
        {
            "name": "Stock Alpha API",
            "docs_url": "/docs",
            "frontend_hint": "Build frontend/ with Vite to serve the dashboard here.",
        }
    )


@app.get("/health")
def health() -> dict:
    repo = ClickHouseRepository()
    db_ok = repo.ping()
    if not db_ok:
        raise HTTPException(status_code=503, detail="clickhouse unavailable")
    return success_response(
        {
            "status": "ok",
            "database": settings.clickhouse_database,
            "scheduler_enabled": settings.enable_scheduler,
        }
    )


def _scheduled_daily_update() -> None:
    try:
        from app.jobs.daily_update import run_daily_update

        result = run_daily_update()
        logger.info("Daily update finished: %s", result)
    except Exception as exc:  # pragma: no cover - scheduler runtime path
        logger.exception("Daily update failed", exc_info=exc)
