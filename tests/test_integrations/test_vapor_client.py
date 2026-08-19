"""
Test untuk app.integrations.vapor_client -- fetch_batches(),
fetch_threshold_for_grade(), build_hasil_sortir_payload(),
send_hasil_sortir_payload(), send_grading_result(). httpx.AsyncClient
di-mock di semua test, tidak ada request ke Vapor production asli.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.integrations import vapor_client
from app.models.grading_result import GradingResult


def _patch_client(json_data=None, raise_error=None):
    """
    Ganti httpx.AsyncClient dengan mock: .get()/.post() balikin response
    yang .json()-nya json_data, atau raise_for_status() raise raise_error
    kalau diisi (simulasi network/HTTP error).
    """
    mock_response = MagicMock()
    mock_response.json.return_value = json_data
    if raise_error is not None:
        mock_response.raise_for_status.side_effect = raise_error
    else:
        mock_response.raise_for_status.return_value = None

    mock_instance = AsyncMock()
    mock_instance.get.return_value = mock_response
    mock_instance.post.return_value = mock_response

    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__.return_value = mock_instance
    mock_client_cm.__aexit__.return_value = False

    return patch("app.integrations.vapor_client.httpx.AsyncClient", return_value=mock_client_cm)


def _sample_grading_result(grade=2):
    return GradingResult(
        device_id="esp32cam-01",
        batch_id=1,
        timestamp="2026-08-18T11:00:00Z",
        diameter_cm=7.8,
        orange_percentage=82.0,
        weight_grams=155.0,
        factor_scores={},
        final_score=0.85,
        grade=grade,
        shape_normal=True,
    )


@pytest.mark.asyncio
async def test_fetch_batches_returns_list_on_success():
    fake_batches = [{"id": 1, "selesaiPada": None, "mulaiPada": "2026-08-18T00:00:00Z"}]
    with _patch_client(json_data=fake_batches):
        result = await vapor_client.fetch_batches()
    assert result == fake_batches


@pytest.mark.asyncio
async def test_fetch_batches_returns_none_on_http_error():
    with _patch_client(raise_error=httpx.ConnectError("boom")):
        result = await vapor_client.fetch_batches()
    assert result is None


@pytest.mark.asyncio
async def test_fetch_threshold_for_grade_finds_matching_row():
    fake_rows = [
        {"retailGrade": {"id": 1}, "diameterMin": 5.8, "diameterMaks": 7.0,
         "beratMin": 115.0, "beratMaks": 150.0, "warnaOranye": 90.0},
        {"retailGrade": {"id": 2}, "diameterMin": 4.0, "diameterMaks": 5.0,
         "beratMin": 80.0, "beratMaks": 110.0, "warnaOranye": 70.0},
    ]
    with _patch_client(json_data=fake_rows):
        result = await vapor_client.fetch_threshold_for_grade(2)
    assert result["beratMin"] == 80.0


@pytest.mark.asyncio
async def test_fetch_threshold_for_grade_returns_none_when_not_found():
    fake_rows = [{"retailGrade": {"id": 1}, "diameterMin": 5.8}]
    with _patch_client(json_data=fake_rows):
        result = await vapor_client.fetch_threshold_for_grade(99)
    assert result is None


@pytest.mark.asyncio
async def test_fetch_threshold_for_grade_returns_none_on_http_error():
    with _patch_client(raise_error=httpx.ConnectError("boom")):
        result = await vapor_client.fetch_threshold_for_grade(1)
    assert result is None


def test_build_hasil_sortir_payload_maps_fields_and_grade_kelas():
    result = _sample_grading_result(grade=2)
    payload = vapor_client.build_hasil_sortir_payload(result)
    assert payload == {
        "batchId": 1,
        "gradeKelas": "B",
        "waktuScan": "2026-08-18T11:00:00Z",
        "diameter": 7.8,
        "berat": 155.0,
        "warnaOranye": 82.0,
        "bentukWajar": True,
    }


@pytest.mark.asyncio
async def test_send_hasil_sortir_payload_returns_true_on_success():
    with _patch_client(json_data={"id": 99}):
        sent = await vapor_client.send_hasil_sortir_payload({"batchId": 1})
    assert sent is True


@pytest.mark.asyncio
async def test_send_hasil_sortir_payload_returns_false_on_http_error():
    with _patch_client(raise_error=httpx.ConnectError("boom")):
        sent = await vapor_client.send_hasil_sortir_payload({"batchId": 1})
    assert sent is False


@pytest.mark.asyncio
async def test_send_grading_result_still_works_end_to_end():
    result = _sample_grading_result(grade=1)
    with _patch_client(json_data={"id": 1}):
        sent = await vapor_client.send_grading_result(result)
    assert sent is True
