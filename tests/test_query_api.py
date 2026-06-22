from __future__ import annotations

from fastapi import HTTPException

from app.api.query import _parse_symbols, _resolve_order_by, _resolve_order_dir, validate_read_only_sql


def test_validate_read_only_sql_accepts_select_query() -> None:
    sql = validate_read_only_sql("SELECT symbol, close FROM stock_daily LIMIT 10;")
    assert sql == "SELECT symbol, close FROM stock_daily LIMIT 10"


def test_validate_read_only_sql_rejects_mutation_query() -> None:
    try:
        validate_read_only_sql("ALTER TABLE stock_daily DELETE WHERE symbol = '000001'")
    except HTTPException as exc:
        assert exc.status_code == 400
        assert "read-only" in str(exc.detail)
    else:  # pragma: no cover - safety check
        raise AssertionError("mutation query should be rejected")


def test_parse_symbols_merges_single_and_list() -> None:
    symbols = _parse_symbols("000001", "000333,600519")
    assert symbols == ["000001", "000333", "600519"]


def test_resolve_order_by_and_dir() -> None:
    assert _resolve_order_by("score", {"score": "s.score"}) == "s.score"
    assert _resolve_order_dir("desc") == "DESC"
