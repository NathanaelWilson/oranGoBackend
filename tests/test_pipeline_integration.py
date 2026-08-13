"""
Test integrasi: pastikan seluruh pipeline grading (services/grading_service.py)
jalan dari bytes foto mentah sampai GradingResult, tanpa error di setiap
tahap (preprocessing -> segmentasi -> ukur -> grading).

Pengiriman ke Vapor sengaja dibiarkan gagal (tidak ada server Vapor waktu
test) — process_grading harus tetap mengembalikan hasil walau Vapor down.
"""

import os
import pytest

from app.services.grading_service import process_grading

SAMPLE_IMAGE = os.path.join(
    os.path.dirname(__file__), "sample_images", "jeruk_1.jpeg"
)


@pytest.mark.asyncio
async def test_process_grading_end_to_end():
    with open(SAMPLE_IMAGE, "rb") as f:
        image_bytes = f.read()

    result = await process_grading(
        image_bytes_1=image_bytes,
        image_bytes_2=image_bytes,
        device_id="esp32-integration-test",
        batch_id=None,
        timestamp="2026-08-11T10:00:00Z",
        weight_grams=120.0,
    )

    assert result.grade in (1, 2, 3, 4, 5)
    assert 0.0 <= result.final_score <= 1.0
    assert result.diameter_cm >= 0.0
    assert 0.0 <= result.orange_percentage <= 100.0
    assert set(result.factor_scores.keys()) == {"size", "color", "weight"}
