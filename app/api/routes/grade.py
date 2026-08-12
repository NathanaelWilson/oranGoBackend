"""
Endpoint utama: terima foto + metadata dari ESP32, jalankan pipeline
grading penuh (services/grading_service.py), kembalikan hasilnya.
"""

import json
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from pydantic import ValidationError

from app.api.schemas.request_schema import GradeRequestMetadata
from app.api.schemas.response_schema import GradeResponse
from app.services.grading_service import process_grading
from app.utils.logger import get_logger

router = APIRouter(tags=["grading"])
logger = get_logger(__name__)


@router.post("/grade", response_model=GradeResponse)
async def grade_fruit(
    photo: UploadFile = File(..., description="Foto jeruk (JPEG/PNG)"),
    metadata: str = Form(..., description="JSON string sesuai GradeRequestMetadata"),
):
    """
    multipart/form-data:
    - photo: file foto
    - metadata: JSON string, contoh:
      {"device_id": "esp32-01", "timestamp": "2026-08-11T10:00:00Z", "weight_grams": 120.5}
    """
    try:
        meta_dict = json.loads(metadata)
        meta = GradeRequestMetadata(**meta_dict)
    except (json.JSONDecodeError, ValidationError) as e:
        raise HTTPException(status_code=422, detail=f"Metadata tidak valid: {e}")

    image_bytes = await photo.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="File foto kosong")

    try:
        result = await process_grading(
            image_bytes=image_bytes,
            device_id=meta.device_id,
            batch_id=meta.batch_id,
            timestamp=meta.timestamp,
            weight_grams=meta.weight_grams,
            reference_marker_diameter_cm=meta.reference_marker_diameter_cm,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception:
        logger.exception("Pipeline grading gagal untuk device=%s", meta.device_id)
        raise HTTPException(status_code=500, detail="Gagal memproses foto")

    return result.to_dict()
