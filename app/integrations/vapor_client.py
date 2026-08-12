"""
Kirim hasil grading ke Vapor — satu-satunya jembatan ke database. Vapor
juga yang serve dashboard iPad, jadi begitu data sampai di sini otomatis
muncul di dashboard.
"""

import httpx
from app.config import settings
from app.models.grading_result import GradingResult
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def send_grading_result(result: GradingResult) -> bool:
    """
    POST hasil grading ke VAPOR_API_URL (settings.VAPOR_API_URL).

    Return True kalau sukses (2xx), False kalau gagal — caller
    (grading_service.process_grading) yang putuskan mau retry atau cukup
    log saja; kegagalan di sini tidak boleh menggagalkan response ke ESP32,
    karena ESP32 harus tetap dapat hasil grading-nya secara langsung.

    TODO: sesuaikan path "/grading-results" dan skema payload kalau
    kontrak endpoint di Vapor berbeda.
    """
    if not settings.VAPOR_API_URL:
        logger.warning("VAPOR_API_URL kosong, lewati pengiriman ke Vapor")
        return False

    headers = {}
    if settings.VAPOR_API_KEY:
        headers["Authorization"] = f"Bearer {settings.VAPOR_API_KEY}"

    try:
        # trust_env=False: jangan ikut proxy environment variable OS
        # (ALL_PROXY/HTTPS_PROXY dll) — ini komunikasi service-internal ke
        # Vapor lewat URL eksplisit dari settings, tidak boleh dibelokkan
        # proxy sistem yang mungkin ke-set untuk keperluan lain.
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            response = await client.post(
                f"{settings.VAPOR_API_URL}/grading-results",
                json=result.to_dict(),
                headers=headers,
            )
            response.raise_for_status()
            return True
    except httpx.HTTPError as e:
        logger.error("Gagal kirim hasil grading ke Vapor: %s", e)
        return False
