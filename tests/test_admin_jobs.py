from __future__ import annotations

from pathlib import Path

from app.jobs import admin


def test_init_clickhouse_schema_executes_all_statements(monkeypatch, tmp_path: Path) -> None:
    schema_dir = tmp_path / "app" / "db"
    schema_dir.mkdir(parents=True)
    schema_path = schema_dir / "schema.sql"
    schema_path.write_text("CREATE TABLE a (id UInt8); CREATE TABLE b (id UInt8);", encoding="utf-8")

    commands = []

    class DummyRepo:
        def command(self, sql):
            commands.append(sql)

    monkeypatch.setattr(admin, "BASE_DIR", tmp_path)
    monkeypatch.setattr(admin, "ClickHouseRepository", DummyRepo)

    result = admin.init_clickhouse_schema()

    assert result["success"] is True
    assert result["statements_executed"] == 2
    assert commands == ["CREATE TABLE a (id UInt8)", "CREATE TABLE b (id UInt8)"]
