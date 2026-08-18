"""
Test untuk app.services.batch_state (cache in-memory) & endpoint
POST /batch/activate, POST /batch/stop, GET /batch/active.

Lihat 03-Decisions/Integrasi ERD Vapor - Threshold, Batch, Bentuk Wajar.md
di Obsidian vault soal kenapa ini cache push-based (dari Vapor), bukan
fetch per-grading.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import batch_state
from app.models.threshold_config import ThresholdConfig

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_batch_state():
    """Pastikan tiap test mulai dari state bersih (tidak ada batch aktif)."""
    batch_state.deactivate_batch()
    yield
    batch_state.deactivate_batch()


def test_no_active_batch_by_default():
    assert batch_state.get_active_batch_id() is None
    assert batch_state.get_active_threshold() == ThresholdConfig.default()


def test_activate_batch_updates_cache():
    response = client.post("/batch/activate", json={
        "batch_id": 7,
        "threshold": {
            "diameter_min": 5.0,
            "diameter_maks": 9.0,
            "berat_min": 70.0,
            "berat_maks": 200.0,
            "warna_oranye": 40.0,
        },
    })
    assert response.status_code == 200
    assert response.json()["active_batch_id"] == 7

    assert batch_state.get_active_batch_id() == 7
    threshold = batch_state.get_active_threshold()
    assert threshold.size_min_cm == 5.0
    assert threshold.size_max_cm == 9.0
    assert threshold.weight_min_g == 70.0
    assert threshold.weight_max_g == 200.0
    assert threshold.color_min_pct == 40.0


def test_stop_batch_resets_cache_to_default():
    client.post("/batch/activate", json={
        "batch_id": 7,
        "threshold": {
            "diameter_min": 5.0, "diameter_maks": 9.0,
            "berat_min": 70.0, "berat_maks": 200.0, "warna_oranye": 40.0,
        },
    })
    assert batch_state.get_active_batch_id() == 7

    response = client.post("/batch/stop", json={"batch_id": 7})
    assert response.status_code == 200

    assert batch_state.get_active_batch_id() is None
    assert batch_state.get_active_threshold() == ThresholdConfig.default()


def test_get_active_batch_reflects_cache():
    client.post("/batch/activate", json={
        "batch_id": 3,
        "threshold": {
            "diameter_min": 4.5, "diameter_maks": 8.0,
            "berat_min": 50.0, "berat_maks": 150.0, "warna_oranye": 30.0,
        },
    })
    response = client.get("/batch/active")
    assert response.status_code == 200
    body = response.json()
    assert body["active_batch_id"] == 3
    assert body["threshold"]["diameter_min"] == 4.5


def test_activate_batch_missing_threshold_field_returns_422():
    response = client.post("/batch/activate", json={
        "batch_id": 1,
        "threshold": {"diameter_min": 4.5},  # field lain hilang
    })
    assert response.status_code == 422
