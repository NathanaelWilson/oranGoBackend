"""
Kirim grade ke ESP32-C6 — device ini pegang LED indikator grade (lihat
handleSetGrade() di firmware C6, endpoint POST /set-grade), dipakai buat
kasih sinyal fisik grade berapa yang baru saja diproses.

Beda dengan vapor_client.py: modul ini SENGAJA cuma kirim angka grade-nya
saja (bukan seluruh GradingResult) — ESP32-C6 cuma butuh tahu grade buat
nyalain LED yang sesuai, data lengkap (diameter, warna, berat, dst) sudah
cukup dikirim ke Vapor buat disimpan ke DB.

Kontrak JSON body POST /set-grade (2026-08-19, field baru "valid_object"
buat deteksi objek bukan-jeruk -- lihat grading_service.process_grading &
SOLIDITY_REJECT_THRESHOLD di app/vision/segmentation.py):
    - grading normal:  {"valid_object": true, "grade": 1-5}
    - objek bukan jeruk (mis. tangan): {"valid_object": false}  (tanpa "grade")
Firmware C6 WAJIB baca "valid_object" dulu sebelum baca "grade" -- kalau
false, "grade" tidak ada sama sekali (bukan default 0), jangan diasumsikan ada.
"""

import httpx
from app.config import settings
from app.models.grading_result import GradingResult
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def _post_set_grade(payload: dict) -> bool:
    """Helper bersama notify_esp() & notify_esp_invalid_object() -- POST ke /set-grade."""
    if not settings.ESP_CALLBACK_ENABLED or not settings.ESP_C6_URL:
        return False

    try:
        async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
            response = await client.post(
                f"{settings.ESP_C6_URL}/set-grade",
                json=payload,
            )
            response.raise_for_status()
            return True
    except httpx.HTTPError as e:
        logger.error("Gagal kirim data ke ESP32-C6: %s", e)
        return False


async def notify_esp(result: GradingResult) -> bool:
    """
    POST {"valid_object": true, "grade": <1-5>} ke
    http://{settings.ESP_C6_URL}/set-grade.

    Return False (bukan raise) kalau ESP_CALLBACK_ENABLED mati, URL belum
    diisi, atau device tidak merespon/gagal — kegagalan di sini tidak
    boleh menggagalkan response utama ke ESP32-CAM ataupun pengiriman ke
    Vapor (lihat grading_service.process_grading).
    """
    return await _post_set_grade({"valid_object": True, "grade": result.grade})


async def notify_esp_invalid_object() -> bool:
    """
    POST {"valid_object": false} ke ESP32-C6 -- dipanggil grading_service.py
    saat solidity di bawah SOLIDITY_REJECT_THRESHOLD (objek yang diletakkan
    kemungkinan besar bukan jeruk sama sekali, mis. tangan). Tidak ada
    "grade" di payload ini, karena memang tidak ada grading yang dijalankan.
    """
    return await _post_set_grade({"valid_object": False})
