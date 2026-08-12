"""
Orchestration: gabungkan vision + grading + integrations jadi satu pipeline
lengkap, dari bytes foto mentah sampai GradingResult yang sudah dikirim ke
Vapor.

Ini satu-satunya fungsi yang dipanggil route /grade (app/api/routes/grade.py)
— route sendiri tidak tahu detail vision/grading, cuma urus HTTP layer.
"""

import cv2
import numpy as np
from typing import Optional

from app.config import settings
from app.vision.preprocessing import preprocess_image
from app.vision.segmentation import segment_fruit
from app.vision.measurements import calculate_diameter_cm
from app.vision.color_analyzer import calculate_orange_percentage
from app.grading.grader import calculate_grade
from app.storage.image_store import save_raw_image
from app.integrations.vapor_client import send_grading_result
from app.models.grading_result import GradingResult
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def process_grading(
    image_bytes: bytes,
    device_id: str,
    batch_id: Optional[str],
    timestamp: str,
    weight_grams: float,
    reference_marker_diameter_cm: Optional[float] = None,
) -> GradingResult:
    """
    Jalankan pipeline penuh satu sesi grading:

    1. Simpan foto mentah (opsional, untuk audit/debug)
    2. Decode bytes -> np.ndarray (cv2.imdecode)
    3. Preprocessing (resize, denoise, koreksi cahaya)
    4. Segmentasi buah dari background
    5. Ukur diameter (cm) & hitung %warna oranye dari hasil segmentasi
    6. Weighted scoring -> grade 1-5 (app/grading/grader.py)
    7. Kirim hasil ke Vapor (kegagalan di sini tidak menggagalkan pipeline —
       ESP32 tetap harus dapat hasilnya lewat response HTTP)
    """
    image_path = save_raw_image(image_bytes, device_id)

    np_arr = np.frombuffer(image_bytes, dtype=np.uint8)
    raw_image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    if raw_image is None:
        raise ValueError("Gagal decode foto — pastikan format JPEG/PNG valid")

    processed = preprocess_image(raw_image)
    mask = segment_fruit(processed)

    diameter_cm = calculate_diameter_cm(
        mask,
        px_per_cm=settings.PX_PER_CM,
        reference_marker_diameter_cm=reference_marker_diameter_cm,
    )
    orange_percentage = calculate_orange_percentage(processed, mask)

    result = calculate_grade(
        device_id=device_id,
        batch_id=batch_id,
        timestamp=timestamp,
        diameter_cm=diameter_cm,
        orange_percentage=orange_percentage,
        weight_grams=weight_grams,
        image_path=image_path,
    )

    logger.info(
        "Grading selesai: device=%s grade=%s final_score=%.4f diameter=%.2fcm warna=%.1f%%",
        device_id, result.grade, result.final_score, diameter_cm, orange_percentage,
    )

    sent = await send_grading_result(result)
    if not sent:
        logger.warning("Hasil grading device=%s belum tersimpan di Vapor", device_id)

    return result
