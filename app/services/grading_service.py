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
from app.vision.segmentation import (
    segment_fruit,
    calculate_solidity,
    SOLIDITY_WARNING_THRESHOLD,
    SOLIDITY_REJECT_THRESHOLD,
)
from app.vision.measurements import calculate_diameter_cm
from app.vision.color_analyzer import calculate_combined_orange_percentage
from app.grading.grader import calculate_grade
from app.storage.image_store import save_raw_image
from app.integrations.vapor_client import send_grading_result, build_hasil_sortir_payload
from app.integrations.esp_client import notify_esp, notify_esp_invalid_object
from app.services import batch_state, vapor_retry_queue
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
    timestamp: str,
    weight_grams: float,
    reference_marker_diameter_cm: Optional[float] = None,
) -> Optional[GradingResult]:
    """
    Jalankan pipeline penuh satu sesi grading dari 2 foto (2 sisi buah yang
    sama, supaya seluruh permukaan buah ter-capture):

    1. Ambil batch_id & threshold aktif dari CACHE in-memory
       (app.services.batch_state) -- BUKAN fetch ke Vapor di sini. Cache ini
       di-update sekali per batch lewat POST /batch/activate, dipanggil
       Vapor begitu operator klik Start di iPad (lihat
       app/api/routes/batch.py). Ini sengaja supaya grading per buah tidak
       nambah HTTP round-trip ke Vapor.
    2. Simpan kedua foto mentah (opsional, untuk audit/debug)
    3. Decode -> preprocess -> segmentasi tiap foto secara independen
    4. Ukur diameter tiap foto lalu dirata-rata (2 sisi buah bulat yang sama
       seharusnya menghasilkan estimasi diameter yang mirip, rata-rata
       mengurangi noise dibanding 1 foto saja)
    5. Hitung %warna oranye gabungan dari kedua foto (area-weighted, lihat
       color_analyzer.calculate_combined_orange_percentage) supaya mewakili
       keseluruhan permukaan buah, bukan cuma satu sisi
    6. Hitung solidity (bentuk) tiap foto, dirata-rata:
       - Kalau di bawah SOLIDITY_REJECT_THRESHOLD, objek dianggap BUKAN
         jeruk sama sekali (mis. tangan) -- pipeline berhenti DI SINI, tidak
         ada grading/kirim ke Vapor (tidak ada kolom buat itu di
         hasil_sortir), ESP32-C6 dikasih tahu lewat notify_esp_invalid_object(),
         return None ke caller (app/api/routes/grade.py yang urus response
         HTTP-nya).
       - Selain itu, shape_normal = avg_solidity >= SOLIDITY_WARNING_THRESHOLD
         (dipetakan ke kolom `bentuk_wajar` boolean saat dikirim ke Vapor --
         ini sinyal KUALITAS jeruk asli, beda dari cek identitas di atas,
         lihat catatan di app/vision/segmentation.py).
    7. Weighted scoring -> grade 1-5 (app/grading/grader.py), pakai
       threshold aktif dari langkah 1
    8. Kirim hasil lengkap ke Vapor & kirim grade saja ke ESP32-C6 (kegagalan
       di kedua langkah ini tidak menggagalkan pipeline — ESP32-CAM tetap
       harus dapat hasilnya lewat response HTTP)

    NOTE: batch_id TIDAK diterima sebagai parameter lagi -- sekarang selalu
    dibaca dari cache batch_state (keputusan 2026-08-13, lihat 03-Decisions).
    Kalau belum ada batch yang diaktifkan (operator belum klik Start di
    iPad), batch_id = None dan threshold = default lokal -- grading tetap
    jalan, cuma tidak terikat batch resmi manapun.
    """
    batch_id = batch_state.get_active_batch_id()
    thresholds = batch_state.get_active_threshold()

    image_path_1 = save_raw_image(image_bytes_1, device_id, suffix="side1")
    image_path_2 = save_raw_image(image_bytes_2, device_id, suffix="side2")

    processed_1, mask_1 = _decode_and_segment(image_bytes_1)
    processed_2, mask_2 = _decode_and_segment(image_bytes_2)

    solidity_1 = calculate_solidity(processed_1)
    solidity_2 = calculate_solidity(processed_2)
    avg_solidity = (solidity_1 + solidity_2) / 2

    if avg_solidity < SOLIDITY_REJECT_THRESHOLD:
        logger.warning(
            "Objek device=%s ditolak sebelum grading: solidity=%.4f di bawah "
            "SOLIDITY_REJECT_THRESHOLD=%.2f (kemungkinan bukan jeruk)",
            device_id, avg_solidity, SOLIDITY_REJECT_THRESHOLD,
        )
        esp_notified = await notify_esp_invalid_object()
        if not esp_notified and settings.ESP_CALLBACK_ENABLED:
            logger.warning("Sinyal objek-invalid gagal dikirim ke ESP32-C6 (device=%s)", device_id)
        return None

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

    shape_normal = avg_solidity >= SOLIDITY_WARNING_THRESHOLD

    result = calculate_grade(
        device_id=device_id,
        batch_id=batch_id,
        timestamp=timestamp,
        diameter_cm=diameter_cm,
        orange_percentage=orange_percentage,
        weight_grams=weight_grams,
        image_paths=[p for p in (image_path_1, image_path_2) if p],
        thresholds=thresholds,
        shape_normal=shape_normal,
    )

    logger.info(
        "Grading selesai: device=%s grade=%s final_score=%.4f diameter=%.2fcm "
        "warna=%.1f%% berat=%.1fg solidity=%.4f bentuk_wajar=%s batch_id=%s",
        device_id, result.grade, result.final_score, diameter_cm, orange_percentage,
        weight_grams, avg_solidity, shape_normal, batch_id,
    )
    for factor_name, fs in result.factor_scores.items():
        logger.info(
            "  faktor=%-6s raw_value=%.2f score=%.4f weight=%.2f weighted_score=%.4f",
            factor_name, fs.raw_value, fs.score, fs.weight, fs.weighted_score,
        )

    sent = await send_grading_result(result)
    if not sent:
        vapor_retry_queue.enqueue(build_hasil_sortir_payload(result))
        logger.warning(
            "Hasil grading device=%s belum tersimpan di Vapor, dimasukkan ke "
            "retry queue (ukuran queue=%d)",
            device_id, vapor_retry_queue.queue_size(),
        )

    esp_notified = await notify_esp(result)
    if not esp_notified and settings.ESP_CALLBACK_ENABLED:
        logger.warning("Grade device=%s gagal dikirim ke ESP32-C6", device_id)

    return result
