"""Base coupée (quota Neon, panne) : le serveur démarre quand même et répond 503 avec un message clair."""

import json
from unittest.mock import patch

from sqlalchemy.exc import OperationalError
from starlette.requests import Request

from app import main


def _request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/api/v1/categories", "headers": [], "query_string": b""})


def test_database_error_returns_503_in_french() -> None:
    exc = OperationalError("SELECT 1", {}, Exception("quota exceeded"))
    response = main.database_unavailable_handler(_request(), exc)
    body = json.loads(response.body)
    assert response.status_code == 503
    assert body["code"] == "service_unavailable"
    assert "indisponible" in body["detail"]


def test_startup_skips_database_steps_when_unreachable() -> None:
    with patch.object(main, "_database_reachable", return_value=False), \
         patch.object(main, "_bootstrap_database_if_needed") as boot, \
         patch.object(main, "_ensure_admin_account") as admin, \
         patch.object(main, "_seed_official_lists") as seed:
        main.on_startup()
    boot.assert_not_called()
    admin.assert_not_called()
    seed.assert_not_called()


def test_ping_does_not_touch_database() -> None:
    with patch.object(main, "SessionLocal") as session:
        from fastapi import BackgroundTasks

        assert main.ping(BackgroundTasks()) == {"pong": "ok"}
    session.assert_not_called()
