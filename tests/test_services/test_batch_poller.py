"""
Test untuk app.services.batch_poller -- poll_once() nge-update batch_state
cache berdasarkan GET /batches + GET /aturan-threshold. vapor_client
di-mock, tidak ada request ke Vapor production asli.
"""

from unittest.mock import AsyncMock, patch

import pytest

from app.services import batch_poller, batch_state
from app.models.threshold_config import ThresholdConfig


@pytest.fixture(autouse=True)
def reset_batch_state():
    batch_state.deactivate_batch()
    yield
    batch_state.deactivate_batch()


FAKE_THRESHOLD_ROW = {
    "retailGrade": {"id": 1},
    "diameterMin": 5.8, "diameterMaks": 7.0,
    "beratMin": 115.0, "beratMaks": 150.0,
    "warnaOranye": 90.0,
}


@pytest.mark.asyncio
async def test_poll_once_activates_batch_when_active_batch_found():
    fake_batches = [
        {"id": 5, "selesaiPada": None, "mulaiPada": "2026-08-18T09:00:00Z",
         "retailGrade": {"id": 1}},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)), \
         patch("app.services.batch_poller.fetch_threshold_for_grade", new=AsyncMock(return_value=FAKE_THRESHOLD_ROW)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 5
    threshold = batch_state.get_active_threshold()
    assert threshold.size_min_cm == 5.8
    assert threshold.weight_min_g == 115.0


@pytest.mark.asyncio
async def test_poll_once_deactivates_when_no_active_batch():
    batch_state.activate_batch(1, ThresholdConfig.default())
    fake_batches = [
        {"id": 5, "selesaiPada": "2026-08-18T09:00:00Z", "mulaiPada": "2026-08-17T09:00:00Z",
         "retailGrade": {"id": 1}},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() is None


@pytest.mark.asyncio
async def test_poll_once_picks_most_recently_started_when_multiple_active():
    fake_batches = [
        {"id": 1, "selesaiPada": None, "mulaiPada": "2026-08-17T09:00:00Z", "retailGrade": {"id": 1}},
        {"id": 2, "selesaiPada": None, "mulaiPada": "2026-08-18T09:00:00Z", "retailGrade": {"id": 1}},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)), \
         patch("app.services.batch_poller.fetch_threshold_for_grade", new=AsyncMock(return_value=FAKE_THRESHOLD_ROW)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 2


@pytest.mark.asyncio
async def test_poll_once_leaves_cache_unchanged_when_fetch_batches_fails():
    batch_state.activate_batch(9, ThresholdConfig.default())
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=None)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 9


@pytest.mark.asyncio
async def test_poll_once_leaves_cache_unchanged_when_threshold_fetch_fails():
    batch_state.activate_batch(9, ThresholdConfig.default())
    fake_batches = [
        {"id": 5, "selesaiPada": None, "mulaiPada": "2026-08-18T09:00:00Z", "retailGrade": {"id": 1}},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)), \
         patch("app.services.batch_poller.fetch_threshold_for_grade", new=AsyncMock(return_value=None)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 9


@pytest.mark.asyncio
async def test_poll_once_skips_update_when_active_batch_has_no_retail_grade():
    batch_state.activate_batch(9, ThresholdConfig.default())
    fake_batches = [
        {"id": 5, "selesaiPada": None, "mulaiPada": "2026-08-18T09:00:00Z", "retailGrade": None},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 9


@pytest.mark.asyncio
async def test_run_poller_survives_poll_once_exception(monkeypatch):
    """
    Satu siklus gagal (exception di poll_once) tidak boleh menjatuhkan
    loop -- poller harus lanjut ke iterasi berikutnya (spec: Error handling).
    """
    import asyncio

    call_count = 0

    async def _boom():
        nonlocal call_count
        call_count += 1
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(batch_poller, "poll_once", _boom)

    async def _fast_sleep(_seconds):
        raise asyncio.CancelledError()

    monkeypatch.setattr(batch_poller.asyncio, "sleep", _fast_sleep)

    with pytest.raises(asyncio.CancelledError):
        await batch_poller.run_poller(interval_seconds=8)

    assert call_count == 1
