from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from threading import Lock
from typing import Any, Callable
from uuid import uuid4

import pandas as pd

from app.config import get_settings
from app.db.clickhouse import ClickHouseRepository

TaskHandler = Callable[[Callable[[int, int, str], None]], dict]

TASK_HISTORY_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS job_task_history
(
    task_id String,
    task_type String,
    status String,
    parameters_json String,
    progress_current UInt32,
    progress_total UInt32,
    progress_percent Float64,
    progress_message String,
    result_json String,
    error_message String,
    created_at DateTime,
    started_at Nullable(DateTime),
    finished_at Nullable(DateTime),
    duration_seconds Float64,
    updated_at DateTime
)
ENGINE = ReplacingMergeTree(updated_at)
ORDER BY task_id
"""


def _utcnow() -> datetime:
    return datetime.now().replace(microsecond=0)


def _to_json(value: Any) -> str:
    if value in (None, ""):
        return ""
    return json.dumps(value, ensure_ascii=False, default=str)


def _from_json(value: str) -> Any:
    if not value:
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


@dataclass
class TaskSnapshot:
    task_id: str
    task_type: str
    status: str
    parameters_json: str
    progress_current: int
    progress_total: int
    progress_percent: float
    progress_message: str
    result_json: str
    error_message: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    duration_seconds: float
    updated_at: datetime

    def as_record(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "task_type": self.task_type,
            "status": self.status,
            "parameters_json": self.parameters_json,
            "progress_current": int(self.progress_current),
            "progress_total": int(self.progress_total),
            "progress_percent": float(self.progress_percent),
            "progress_message": self.progress_message,
            "result_json": self.result_json,
            "error_message": self.error_message,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_seconds": float(self.duration_seconds),
            "updated_at": self.updated_at,
        }

    def public_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "task_type": self.task_type,
            "status": self.status,
            "parameters": _from_json(self.parameters_json),
            "progress_current": self.progress_current,
            "progress_total": self.progress_total,
            "progress_percent": round(self.progress_percent, 4),
            "progress_message": self.progress_message,
            "result": _from_json(self.result_json),
            "error_message": self.error_message,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_seconds": round(self.duration_seconds, 2),
            "updated_at": self.updated_at,
        }


class JobTaskStore:
    def __init__(
        self,
        repo: ClickHouseRepository | None = None,
        repo_factory: Callable[[], ClickHouseRepository] | None = None,
    ) -> None:
        self.repo = repo
        self.repo_factory = repo_factory or ClickHouseRepository
        self._table_ready = False
        self._ensure_lock = Lock()

    def _get_repo(self) -> ClickHouseRepository:
        if self.repo is not None:
            return self.repo
        return self.repo_factory()

    def ensure_table(self) -> None:
        if self._table_ready:
            return
        with self._ensure_lock:
            if self._table_ready:
                return
            repo = self._get_repo()
            repo.command(TASK_HISTORY_TABLE_SQL)
            self._table_ready = True

    def insert_snapshot(self, snapshot: TaskSnapshot) -> None:
        self.ensure_table()
        df = pd.DataFrame([snapshot.as_record()])
        repo = self._get_repo()
        repo.insert_df("job_task_history", df)

    def list_tasks(self, limit: int = 20) -> list[dict[str, Any]]:
        self.ensure_table()
        repo = self._get_repo()
        df = repo.query_df(
            """
            SELECT
                task_id,
                task_type,
                status,
                parameters_json,
                progress_current,
                progress_total,
                progress_percent,
                progress_message,
                result_json,
                error_message,
                created_at,
                started_at,
                finished_at,
                duration_seconds,
                updated_at
            FROM job_task_history FINAL
            ORDER BY created_at DESC
            LIMIT %(limit)s
            """,
            parameters={"limit": limit},
        )
        return [self._deserialize_record(record) for record in df.to_dict(orient="records")]

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        self.ensure_table()
        repo = self._get_repo()
        df = repo.query_df(
            """
            SELECT
                task_id,
                task_type,
                status,
                parameters_json,
                progress_current,
                progress_total,
                progress_percent,
                progress_message,
                result_json,
                error_message,
                created_at,
                started_at,
                finished_at,
                duration_seconds,
                updated_at
            FROM job_task_history FINAL
            WHERE task_id = %(task_id)s
            LIMIT 1
            """,
            parameters={"task_id": task_id},
        )
        if df.empty:
            return None
        return self._deserialize_record(df.to_dict(orient="records")[0])

    @staticmethod
    def _deserialize_record(record: dict[str, Any]) -> dict[str, Any]:
        return {
            "task_id": record["task_id"],
            "task_type": record["task_type"],
            "status": record["status"],
            "parameters": _from_json(record.get("parameters_json", "")),
            "progress_current": int(record.get("progress_current", 0) or 0),
            "progress_total": int(record.get("progress_total", 0) or 0),
            "progress_percent": round(float(record.get("progress_percent", 0.0) or 0.0), 4),
            "progress_message": record.get("progress_message", ""),
            "result": _from_json(record.get("result_json", "")),
            "error_message": record.get("error_message", ""),
            "created_at": record.get("created_at"),
            "started_at": record.get("started_at"),
            "finished_at": record.get("finished_at"),
            "duration_seconds": round(float(record.get("duration_seconds", 0.0) or 0.0), 2),
            "updated_at": record.get("updated_at"),
        }


class JobTaskManager:
    def __init__(self, store: JobTaskStore | None = None) -> None:
        settings = get_settings()
        self.store = store or JobTaskStore()
        self.executor = ThreadPoolExecutor(
            max_workers=max(1, int(getattr(settings, "job_max_workers", 2))),
            thread_name_prefix="stock-alpha-task",
        )

    def submit_task(self, task_type: str, parameters: dict[str, Any], handler: TaskHandler) -> dict[str, Any]:
        now = _utcnow()
        snapshot = TaskSnapshot(
            task_id=uuid4().hex,
            task_type=task_type,
            status="queued",
            parameters_json=_to_json(parameters),
            progress_current=0,
            progress_total=0,
            progress_percent=0.0,
            progress_message="任务已入队",
            result_json="",
            error_message="",
            created_at=now,
            started_at=None,
            finished_at=None,
            duration_seconds=0.0,
            updated_at=now,
        )
        self.store.insert_snapshot(snapshot)
        self.executor.submit(self._run_task, snapshot, handler)
        return snapshot.public_dict()

    def list_tasks(self, limit: int = 20) -> list[dict[str, Any]]:
        return self.store.list_tasks(limit=limit)

    def get_task(self, task_id: str) -> dict[str, Any] | None:
        return self.store.get_task(task_id)

    def shutdown(self) -> None:
        self.executor.shutdown(wait=False, cancel_futures=False)

    def _run_task(self, snapshot: TaskSnapshot, handler: TaskHandler) -> None:
        snapshot.status = "running"
        snapshot.started_at = _utcnow()
        snapshot.progress_message = "任务执行中"
        snapshot.updated_at = _utcnow()
        self.store.insert_snapshot(snapshot)

        def progress_callback(current: int, total: int, message: str) -> None:
            snapshot.progress_current = max(0, int(current))
            snapshot.progress_total = max(0, int(total))
            snapshot.progress_percent = (
                round((snapshot.progress_current / snapshot.progress_total) * 100, 2)
                if snapshot.progress_total > 0
                else 0.0
            )
            snapshot.progress_message = message
            if snapshot.started_at:
                snapshot.duration_seconds = round((_utcnow() - snapshot.started_at).total_seconds(), 2)
            snapshot.updated_at = _utcnow()
            self.store.insert_snapshot(snapshot)

        try:
            result = handler(progress_callback)
            snapshot.status = "success"
            snapshot.result_json = _to_json(result)
            snapshot.error_message = ""
        except Exception as exc:  # pragma: no cover - async runtime path
            snapshot.status = "failed"
            snapshot.error_message = str(exc)
        finally:
            snapshot.finished_at = _utcnow()
            if snapshot.started_at:
                snapshot.duration_seconds = round((snapshot.finished_at - snapshot.started_at).total_seconds(), 2)
            if snapshot.progress_total > 0 and snapshot.status == "success":
                snapshot.progress_current = snapshot.progress_total
                snapshot.progress_percent = 100.0
                if not snapshot.progress_message:
                    snapshot.progress_message = "任务完成"
            snapshot.updated_at = _utcnow()
            self.store.insert_snapshot(snapshot)


@lru_cache(maxsize=1)
def get_job_task_manager() -> JobTaskManager:
    return JobTaskManager()
