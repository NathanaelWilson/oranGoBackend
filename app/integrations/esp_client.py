"""
Kirim hasil grading balik ke ESP32 — dipakai kalau ESP32 perlu tahu hasilnya
secara aktif, misal buat trigger aktuator sortir fisik ke bin yang sesuai.

Catatan: kalau ESP32 cuma perlu terima response HTTP langsung dari request
awal (synchronous), modul ini mungkin tidak diperlukan — cukup return lewat
response_schema di route /grade. Modul ini relevan kalau ada skenario
callback terpisah (misal ESP tidak menunggu response, backend yang inisiasi
balik).
"""

import httpx
from app.config import settings
from app.models.grading_result import GradingResult


async def notify_esp(esp_ip: str, result: GradingResult) -> bool:
    """
    POST hasil grading ke endpoint callback di firmware ESP32
    (POST http://{esp_ip}/grading-callback, body JSON = GradingResult.to_dict()).

    Return False (bukan raise) kalau ESP tidak merespon/gagal — device
    fisik mungkin sudah pindah state, ini tidak boleh menggagalkan
    response utama ke caller (grading_service sudah balas ke request asal
    lewat response HTTP /grade, callback ini murni tambahan opsional).

    TODO: sesuaikan path endpoint di atas kalau firmware ESP32 pakai
    path/skema payload yang berbeda.
    """
    if not settings.ESP_CALLBACK_ENABLED:
        return False

    try:
        async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
            response = await client.post(
                f"http://{esp_ip}/grading-callback",
                json=result.to_dict(),
            )
            response.raise_for_status()
            return True
    except httpx.HTTPError:
        return False
