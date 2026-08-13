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
from app.vision.color_analyzer import calculate_combined_orange_percentage
from app.grading.grader import calculate_grade
from app.storage.image_store import save_raw_image
from app.integrations.vapor_client import send_grading_result
from app.integrations.esp_client import notify_esp
from app.models.grading_result import GradingResult
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _decode_and_segment(image_bytes: bytes) -> tuple:
    """Decode bytes -> preprocess -> segmentasi satu foto. Return (processed, mask)."""
    np_arr = np.frombuffer(image_bytes, dtype=np.uint8)
    raw_image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
    if raw_image is None:
        raise ValueError("Gagal decode foto — pastikan format JPEG/PNG valid")

    processed = preprocess_image(raw_image)
    mask = segment_fruit(processed)
    return processed, mask


async def process_grading(
    image_bytes_1: bytes,
    image_bytes_2: bytes,
    device_id: str,
    batch_id: Optional[str],
    timestamp: str,
    weight_grams: float,
    reference_marker_diameter_cm: Optional[float] = None,
) -> GradingResult:
    """
    Jalankan pipeline penuh satu sesi grading dari 2 foto (2 sisi buah yang
    sama, supaya seluruh permukaan buah ter-capture):

    1. Simpan kedua foto mentah (opsional, untuk audit/debug)
    2. Decode -> preprocess -> segmentasi tiap foto secara independen
    3. Ukur diameter tiap foto lalu dirata-rata (2 sisi buah bulat yang sama
       seharusnya menghasilkan estimasi diameter yang mirip, rata-rata
       mengurangi noise dibanding 1 foto saja)
    4. Hitung %warna oranye gabungan dari kedua foto (area-weighted, lihat
       color_analyzer.calculate_combined_orange_percentage) supaya mewakili
       keseluruhan permukaan buah, bukan cuma satu sisi
    5. Weighted scoring -> grade 1-5 (app/grading/grader.py)
    6. Kirim hasil lengkap ke Vapor & kirim grade saja ke ESP32-C6 (kegagalan
       di kedua langkah ini tidak menggagalkan pipeline — ESP32-CAM tetap
       harus dapat hasilnya lewat response HTTP)
    """
    image_path_1 = save_raw_image(image_bytes_1, device_id, suffix="side1")
    image_path_2 = save_raw_image(image_bytes_2, device_id, suffix="side2")

    processed_1, mask_1 = _decode_and_segment(image_bytes_1)
    processed_2, mask_2 = _decode_and_segment(image_bytes_2)

    diameter_cm_1 = calculate_diameter_cm(
        mask_1,
        px_per_cm=settings.PX_PER_CM,
        reference_marker_diameter_cm=reference_marker_diameter_cm,
    )
    diameter_cm_2 = calculate_diameter_cm(
        mask_2,
        px_per_cm=settings.PX_PER_CM,
        reference_marker_diameter_cm=reference_marker_diameter_cm,
    )
    diameter_cm = (diameter_cm_1 + diameter_cm_2) / 2

    orange_percentage = calculate_combined_orange_percentage(
        [(processed_1, mask_1), (processed_2, mask_2)]
    )

    result = calculate_grade(
        device_id=device_id,
        batch_id=batch_id,
        timestamp=timestamp,
        diameter_cm=diameter_cm,
        orange_percentage=orange_percentage,
        weight_grams=weight_grams,
        image_paths=[p for p in (image_path_1, image_path_2) if p],
    )

    logger.info(
        "Grading selesai: device=%s grade=%s final_score=%.4f diameter=%.2fcm warna=%.1f%%",
        device_id, result.grade, result.final_score, diameter_cm, orange_percentage,
    )

    sent = await send_grading_result(result)
    if not sent:
        logger.warning("Hasil grading device=%s belum tersimpan di Vapor", device_id)

    esp_notified = await notify_esp(result)
    if not esp_notified and settings.ESP_CALLBACK_ENABLED:
        logger.warning("Grade device=%s gagal dikirim ke ESP32-C6", device_id)

    return result
