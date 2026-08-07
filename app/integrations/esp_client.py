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
    TODO:
    - tentukan endpoint di firmware ESP32 yang menerima callback ini
    - handle kasus ESP tidak merespon (device mungkin sudah pindah state)
    """
    if not settings.ESP_CALLBACK_ENABLED:
        return False
    raise NotImplementedError
