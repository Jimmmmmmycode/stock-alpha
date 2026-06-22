from __future__ import annotations

import pandas as pd

from app.jobs.task_center import JobTaskStore, TaskSnapshot, _utcnow


def test_job_task_store_uses_fresh_repo_instances_and_ensures_table_once() -> None:
    created_repos = []

    class DummyRepo:
        def __init__(self) -> None:
            self.commands = []
            self.inserts = []
            self.queries = []
            created_repos.append(self)

        def command(self, sql, parameters=None, settings=None):
            self.commands.append((sql, parameters, settings))

        def insert_df(self, table: str, df: pd.DataFrame) -> int:
            self.inserts.append((table, len(df.index)))
            return int(len(df.index))

        def query_df(self, sql, parameters=None, settings=None) -> pd.DataFrame:
            self.queries.append((sql, parameters, settings))
            return pd.DataFrame([])

    store = JobTaskStore(repo_factory=DummyRepo)
    snapshot = TaskSnapshot(
        task_id="task-1",
        task_type="load_history",
        status="queued",
        parameters_json="{}",
        progress_current=0,
        progress_total=0,
        progress_percent=0.0,
        progress_message="queued",
        result_json="",
        error_message="",
        created_at=_utcnow(),
        started_at=None,
        finished_at=None,
        duration_seconds=0.0,
        updated_at=_utcnow(),
    )

    store.insert_snapshot(snapshot)
    store.list_tasks(limit=10)

    assert len(created_repos) == 3
    assert len(created_repos[0].commands) == 1
    assert created_repos[1].inserts == [("job_task_history", 1)]
    assert len(created_repos[2].queries) == 1
