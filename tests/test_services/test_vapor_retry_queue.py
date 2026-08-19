"""
Test untuk app.services.vapor_retry_queue -- antrian in-memory buat hasil
grading yang gagal terkirim ke Vapor. send_hasil_sortir_payload() di-mock,
tidak ada request ke Vapor production asli.
"""

from unittest.mock import AsyncMock, patch

import pytest

from app.services import vapor_retry_queue


@pytest.fixture(autouse=True)
def reset_queue():
    """Pastikan tiap test mulai & selesai dari antrian kosong."""
    vapor_retry_queue._queue.clear()
    yield
    vapor_retry_queue._queue.clear()


def test_enqueue_adds_payload_to_queue():
    vapor_retry_queue.enqueue({"batchId": 1})
    assert vapor_retry_queue.queue_size() == 1


@pytest.mark.asyncio
async def test_flush_once_removes_payload_on_success():
    vapor_retry_queue.enqueue({"batchId": 1})
    with patch(
        "app.services.vapor_retry_queue.send_hasil_sortir_payload",
        new=AsyncMock(return_value=True),
    ):
        await vapor_retry_queue.flush_once()
    assert vapor_retry_queue.queue_size() == 0


@pytest.mark.asyncio
async def test_flush_once_keeps_payload_on_failure():
    vapor_retry_queue.enqueue({"batchId": 1})
    with patch(
        "app.services.vapor_retry_queue.send_hasil_sortir_payload",
        new=AsyncMock(return_value=False),
    ):
        await vapor_retry_queue.flush_once()
    assert vapor_retry_queue.queue_size() == 1


@pytest.mark.asyncio
async def test_flush_once_stops_at_first_failure_keeps_rest_in_order():
    vapor_retry_queue.enqueue({"batchId": 1})
    vapor_retry_queue.enqueue({"batchId": 2})
    mock_send = AsyncMock(return_value=False)
    with patch("app.services.vapor_retry_queue.send_hasil_sortir_payload", new=mock_send):
        await vapor_retry_queue.flush_once()
    assert vapor_retry_queue.queue_size() == 2
    mock_send.assert_awaited_once_with({"batchId": 1})


@pytest.mark.asyncio
async def test_flush_once_sends_multiple_on_success():
    vapor_retry_queue.enqueue({"batchId": 1})
    vapor_retry_queue.enqueue({"batchId": 2})
    with patch(
        "app.services.vapor_retry_queue.send_hasil_sortir_payload",
        new=AsyncMock(return_value=True),
    ):
        await vapor_retry_queue.flush_once()
    assert vapor_retry_queue.queue_size() == 0


@pytest.mark.asyncio
async def test_run_retry_worker_survives_flush_exception(monkeypatch):
    """
    Satu siklus gagal (exception di flush_once) tidak boleh menjatuhkan
    loop -- worker harus lanjut ke iterasi berikutnya (spec: Error handling).
    Dites dengan cancel loop setelah 1 iterasi lewat asyncio.CancelledError.
    """
    import asyncio

    call_count = 0

    async def _boom():
        nonlocal call_count
        call_count += 1
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(vapor_retry_queue, "flush_once", _boom)

    async def _fast_sleep(_seconds):
        raise asyncio.CancelledError()

    monkeypatch.setattr(vapor_retry_queue.asyncio, "sleep", _fast_sleep)

    with pytest.raises(asyncio.CancelledError):
        await vapor_retry_queue.run_retry_worker(interval_seconds=8)

    assert call_count == 1
