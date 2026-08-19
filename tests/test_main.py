"""
Test untuk app.main lifespan -- pastikan background task (batch poller &
retry worker) start saat startup dan berhenti bersih saat shutdown, tanpa
melempar exception. run_poller/run_retry_worker di-mock jadi coroutine yang
langsung selesai, supaya test cepat dan tidak menunggu interval asli / hit
Vapor asli.
"""

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app


def test_app_starts_and_stops_background_tasks_cleanly():
    with patch("app.main.run_poller", new=AsyncMock(return_value=None)), \
         patch("app.main.run_retry_worker", new=AsyncMock(return_value=None)):
        with TestClient(app) as client:
            response = client.get("/health")
            assert response.status_code == 200
