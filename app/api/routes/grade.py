"""
Endpoint utama: terima 2 foto (2 sisi buah) + berat dari ESP32-CAM, jalankan
pipeline grading penuh (services/grading_service.py), kembalikan hasilnya.

Kontrak ini mengikuti apa yang benar-benar dikirim firmware ESP32-CAM
(HTTPClient POST multipart manual, field "image1" + "image2" + field
"weight" polos) -- bukan JSON metadata seperti desain awal. device_id/
timestamp tidak ada di payload, jadi diisi otomatis
(settings.DEFAULT_DEVICE_ID + waktu server saat request diterima).
"""

from datetime import datetime, timezone
from fastapi import APIRouter, UploadFile, File, Form, HTTPException

from app.api.schemas.response_schema import GradeResponse
from app.config import settings
from app.services.grading_service import process_grading
from app.utils.logger import get_logger

router = APIRouter(tags=["grading"])
logger = get_logger(__name__)


@router.post("/upload", response_model=GradeResponse)
async def grade_fruit(
    image1: UploadFile = File(..., description="Foto jeruk sisi 1 (JPEG/PNG)"),
    image2: UploadFile = File(..., description="Foto jeruk sisi 2 (JPEG/PNG)"),
    weight: float = Form(..., description="Berat jeruk dalam gram"),
):
    image_bytes_1 = await image1.read()
    image_bytes_2 = await image2.read()
    if not image_bytes_1 or not image_bytes_2:
        raise HTTPException(status_code=400, detail="File foto kosong")

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        result = await process_grading(
            image_bytes_1=image_bytes_1,
            image_bytes_2=image_bytes_2,
            device_id=settings.DEFAULT_DEVICE_ID,
            timestamp=timestamp,
            weight_grams=weight,
            reference_marker_diameter_cm=None,
        )
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception:
        logger.exception("Pipeline grading gagal untuk device=%s", settings.DEFAULT_DEVICE_ID)
        raise HTTPException(status_code=500, detail="Gagal memproses foto")

    if result is None:
        # Solidity di bawah SOLIDITY_REJECT_THRESHOLD -- objek yang difoto
        # kemungkinan besar bukan jeruk (lihat grading_service.process_grading).
        # ESP32-C6 sudah dikasih tahu lewat notify_esp_invalid_object().
        raise HTTPException(
            status_code=422,
            detail="Objek tidak terdeteksi sebagai jeruk (bentuk tidak menyerupai buah)",
        )

    return result.to_dict()
