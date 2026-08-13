"""
Kirim grade ke ESP32-C6 — device ini pegang LED indikator grade (lihat
handleSetGrade() di firmware C6, endpoint POST /set-grade), dipakai buat
kasih sinyal fisik grade berapa yang baru saja diproses.

Beda dengan vapor_client.py: modul ini SENGAJA cuma kirim angka grade-nya
saja (bukan seluruh GradingResult) — ESP32-C6 cuma butuh tahu grade buat
nyalain LED yang sesuai, data lengkap (diameter, warna, berat, dst) sudah
cukup dikirim ke Vapor buat disimpan ke DB.
"""

import httpx
from app.config import settings
from app.models.grading_result import GradingResult
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def notify_esp(result: GradingResult) -> bool:
    """
    POST {"grade": <1-5>} ke http://{settings.ESP_C6_URL}/set-grade.

    Return False (bukan raise) kalau ESP_CALLBACK_ENABLED mati, URL belum
    diisi, atau device tidak merespon/gagal — kegagalan di sini tidak
    boleh menggagalkan response utama ke ESP32-CAM ataupun pengiriman ke
    Vapor (lihat grading_service.process_grading).
    """
    if not settings.ESP_CALLBACK_ENABLED or not settings.ESP_C6_URL:
        return False

    try:
        async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
            response = await client.post(
                f"{settings.ESP_C6_URL}/set-grade",
                json={"grade": result.grade},
            )
            response.raise_for_status()
            return True
    except httpx.HTTPError as e:
        logger.error("Gagal kirim grade ke ESP32-C6: %s", e)
        return False
