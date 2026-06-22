from __future__ import annotations

from types import SimpleNamespace

from app.db import clickhouse


def test_get_clickhouse_client_returns_new_client_per_call(monkeypatch) -> None:
    monkeypatch.setattr(
        clickhouse,
        "get_settings",
        lambda: SimpleNamespace(
            clickhouse_host="example.clickhouse.cloud",
            clickhouse_port=8443,
            clickhouse_user="default",
            clickhouse_password="secret",
            clickhouse_database="default",
            clickhouse_secure=True,
        ),
    )

    created_clients = []

    def fake_get_client(**kwargs):
        client = {"kwargs": kwargs}
        created_clients.append(client)
        return client

    monkeypatch.setattr(clickhouse.clickhouse_connect, "get_client", fake_get_client)

    first = clickhouse.get_clickhouse_client()
    second = clickhouse.get_clickhouse_client()

    assert first is not second
    assert len(created_clients) == 2
