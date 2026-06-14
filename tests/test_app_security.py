import pytest
from fastapi.testclient import TestClient
from decimal import Decimal

import config
from app import SWApp
from exchange import PhemexExchange


def build_client(monkeypatch, tmp_path, *, demo_mode=True):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "app.db"))
    monkeypatch.setattr(config, "DEMO_MODE", demo_mode)
    monkeypatch.setattr(config, "ADMIN_API_KEY", "admin-secret")
    monkeypatch.setattr(config, "PHEMEX_API_KEY", "test-key")
    monkeypatch.setattr(config, "PHEMEX_API_SECRET", "test-secret")
    monkeypatch.setattr(config, "WRITE_RATE_LIMIT_REQUESTS", 100)
    return TestClient(SWApp().app)


def test_dashboard_is_the_default_page(monkeypatch, tmp_path):
    client = build_client(monkeypatch, tmp_path)

    response = client.get("/")

    assert response.status_code == 200
    assert "Phemex Trading Bot Portfolio" in response.text


@pytest.mark.parametrize(
    ("outcome", "expected_state", "positive"),
    [("tp", 15, True), ("sl", 16, False)],
)
def test_demo_scenario_completes_without_external_order(
    monkeypatch, tmp_path, outcome, expected_state, positive
):
    client = build_client(monkeypatch, tmp_path)

    response = client.post("/demo/scenario", json={"outcome": outcome})

    assert response.status_code == 200
    body = response.json()
    assert body["trade"]["state"] == expected_state
    pnl = float(body["trade"]["realized_pnl"])
    assert (pnl > 0) is positive


def test_non_demo_write_requires_admin_key(monkeypatch, tmp_path):
    client = build_client(monkeypatch, tmp_path, demo_mode=False)

    unauthorized = client.post("/stop")
    authorized = client.post(
        "/stop",
        headers={"X-Admin-Key": "admin-secret"},
    )

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200


def test_non_demo_connection_check_uses_admin_key(monkeypatch, tmp_path):
    monkeypatch.setattr(
        PhemexExchange,
        "check_connection",
        lambda self: {"balance_usdt": Decimal("123.45")},
    )
    client = build_client(monkeypatch, tmp_path, demo_mode=False)

    unauthorized = client.post("/admin/exchange/check")
    authorized = client.post(
        "/admin/exchange/check",
        headers={"X-Admin-Key": "admin-secret"},
    )

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    assert authorized.json()["balance_usdt"] == "123.45"


def test_non_demo_startup_requires_admin_key(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "app.db"))
    monkeypatch.setattr(config, "DEMO_MODE", False)
    monkeypatch.setattr(config, "ADMIN_API_KEY", "")

    with pytest.raises(ValueError, match="ADMIN_API_KEY"):
        SWApp()
