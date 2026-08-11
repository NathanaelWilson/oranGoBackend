"""
Endpoint utama: menerima foto + berat dari ESP32, memicu proses grading
lewat grading_service, dan mengembalikan hasilnya.

Bentuk request: multipart/form-data
  - file "image"    -> foto JPEG dari ESP32-CAM
  - field "metadata" -> JSON string sesuai GradeRequestMetadata
    (device_id, weight_grams, timestamp, dst)

Contoh test manual pakai curl (dari root folder project):
    curl -X POST http://localhost:8000/grade \
      -F "image=@tests/sample_images/jeruk_1.jpeg" \
      -F 'metadata={"device_id":"test-01","weight_grams":150.0,"timestamp":"2026-08-10T10:00:00Z"}'
"""

import cv2
import numpy as np
from fastapi import APIRouter, UploadFile, File, Form, HTTPException

from app.api.schemas.request_schema import GradeRequestMetadata
from app.api.schemas.response_schema import GradeResponse
from app.models.fruit_data import FruitData
from app.services.grading_service import (
    process,
    NoFruitDetectedError,
    LowSegmentationQualityError,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(tags=["ingest"])


@router.post("/grade", response_model=GradeResponse)
async def grade_orange(image: UploadFile = File(...), metadata: str = Form(...)):
    try:
        meta = GradeRequestMetadata.model_validate_json(metadata)
    except Exception as e:
        raise HTTPException(status_code=422, detail=f"Metadata tidak valid: {e}")

    image_bytes = await image.read()
    np_arr = np.frombuffer(image_bytes, np.uint8)
    decoded = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    if decoded is None:
        raise HTTPException(status_code=422, detail="Gagal decode file gambar (format tidak didukung?)")

    fruit_data = FruitData(
        device_id=meta.device_id,
        batch_id=meta.batch_id,
        timestamp=meta.timestamp,
        weight_grams=meta.weight_grams,
        image=decoded,
        reference_marker_diameter_cm=meta.reference_marker_diameter_cm,
    )

    try:
        result = await process(fruit_data)
    except NoFruitDetectedError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except LowSegmentationQualityError as e:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Kualitas segmentasi rendah (solidity={e.solidity:.3f}). "
                "Kemungkinan ada reflection/shadow ikut terbaca -- coba foto ulang "
                "atau cek background/pencahayaan."
            ),
        )
    except Exception as e:
        logger.exception(f"[{meta.device_id}] Gagal proses grading tak terduga")
        raise HTTPException(status_code=500, detail=f"Gagal memproses grading: {e}")

    return GradeResponse(
        grade=result.grade,
        score=result.score,
        diameter_cm=result.diameter_cm,
        orange_percentage=result.orange_percentage,
        weight_grams=result.weight_grams,
    )