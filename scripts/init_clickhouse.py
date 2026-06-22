from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.jobs.admin import init_clickhouse_schema  # noqa: E402


def main() -> None:
    result = init_clickhouse_schema()
    print(
        f"Initialized ClickHouse schema from {result['schema_path']} "
        f"with {result['statements_executed']} statements"
    )


if __name__ == "__main__":
    main()
