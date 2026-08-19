"""
Test integrasi: pastikan seluruh pipeline grading (services/grading_service.py)
jalan dari bytes foto mentah sampai GradingResult, tanpa error di setiap
tahap (preprocessing -> segmentasi -> ukur -> grading).

Pengiriman ke Vapor sengaja dipaksa gagal lewat monkeypatch (VAPOR_API_URL="")
supaya test ini TIDAK PERNAH menyentuh Vapor production asli, walau .env
lokal berisi credential asli -- process_grading harus tetap mengembalikan
hasil walau Vapor down/tidak dikonfigurasi, dan payload yang gagal terkirim
harus masuk ke retry queue (app.services.vapor_retry_queue).
"""

import os
import cv2
import numpy as np
import pytest

from app.config import settings
from app.services import vapor_retry_queue
from app.services.grading_service import process_grading

SAMPLE_IMAGE = os.path.join(
    os.path.dirname(__file__), "sample_images", "jeruk_1.jpeg"
)

_ORANGE_BGR = (0, 128, 255)  # dalam rentang LOWER_FRUIT_HSV..UPPER_FRUIT_HSV


def _encode_jpeg(image: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".jpg", image)
    assert ok
    return buf.tobytes()


@pytest.fixture(autouse=True)
def reset_retry_queue():
    vapor_retry_queue._queue.clear()
    yield
    vapor_retry_queue._queue.clear()


@pytest.mark.asyncio
async def test_process_grading_end_to_end(monkeypatch):
    monkeypatch.setattr(settings, "VAPOR_API_URL", "")

    with open(SAMPLE_IMAGE, "rb") as f:
        image_bytes = f.read()

    result = await process_grading(
        image_bytes_1=image_bytes,
        image_bytes_2=image_bytes,
        device_id="esp32-integration-test",
        timestamp="2026-08-11T10:00:00Z",
        weight_grams=120.0,
    )

    assert result.grade in (1, 2, 3, 4, 5)
    assert 0.0 <= result.final_score <= 1.0
    assert result.diameter_cm >= 0.0
    assert 0.0 <= result.orange_percentage <= 100.0
    assert set(result.factor_scores.keys()) == {"size", "color", "weight"}


@pytest.mark.asyncio
async def test_process_grading_enqueues_payload_when_vapor_send_fails(monkeypatch):
    monkeypatch.setattr(settings, "VAPOR_API_URL", "")

    with open(SAMPLE_IMAGE, "rb") as f:
        image_bytes = f.read()

    await process_grading(
        image_bytes_1=image_bytes,
        image_bytes_2=image_bytes,
        device_id="esp32-integration-test",
        timestamp="2026-08-11T10:00:00Z",
        weight_grams=120.0,
    )

    assert vapor_retry_queue.queue_size() == 1


@pytest.mark.asyncio
async def test_process_grading_rejects_non_fruit_object(monkeypatch):
    """
    Objek dengan bentuk jauh dari cembung/bulat (proxy tangan -- lihat
    tests/test_vision/test_segmentation.py untuk validasi solidity-nya
    sendiri) harus ditolak SEBELUM grading: return None, tidak masuk
    retry queue Vapor sama sekali (tidak ada payload yang dibentuk, beda
    dengan kasus Vapor gagal terkirim di atas).
    """
    monkeypatch.setattr(settings, "VAPOR_API_URL", "")

    image = np.zeros((600, 600, 3), dtype=np.uint8)
    cv2.rectangle(image, (270, 40), (330, 560), _ORANGE_BGR, -1)
    cv2.rectangle(image, (40, 270), (560, 330), _ORANGE_BGR, -1)
    image_bytes = _encode_jpeg(image)

    result = await process_grading(
        image_bytes_1=image_bytes,
        image_bytes_2=image_bytes,
        device_id="esp32-integration-test",
        timestamp="2026-08-19T10:00:00Z",
        weight_grams=100.0,
    )

    assert result is None
    assert vapor_retry_queue.queue_size() == 0
