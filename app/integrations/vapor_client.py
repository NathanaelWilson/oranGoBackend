"""
HTTP client ke backend Vapor.

Vapor berperan sebagai jembatan ke database sekaligus yang serve dashboard
ke aplikasi iPad. Backend Python ini TIDAK menyentuh DB secara langsung —
cukup POST hasil grading ke endpoint Vapor, dan Vapor yang urus sisanya
(simpan ke DB, expose data ke app iPad).

Kalau nanti bentuk endpoint/auth di Vapor berubah, cukup ubah di sini
tanpa perlu sentuh grading_service.py.
"""

import httpx
from app.config import settings
from app.models.grading_result import GradingResult


async def send_result(result: GradingResult) -> bool:
    """
    Kirim GradingResult ke Vapor lewat HTTP POST.

    TODO:
    - sesuaikan path endpoint dengan API Vapor (misal "/fruits/results")
    - sesuaikan skema auth (API key di header, atau bearer token, dll)
    - tentukan retry/error handling kalau Vapor unreachable (device offline?)
    """
    url = f"{settings.VAPOR_API_URL}/fruits/results"
    headers = {"Authorization": f"Bearer {settings.VAPOR_API_KEY}"}

    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=result.to_dict(), headers=headers)
        response.raise_for_status()
        return True
