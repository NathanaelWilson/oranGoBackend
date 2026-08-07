"""
Orchestration layer: satu-satunya tempat yang tahu urutan lengkap proses
grading dari awal sampai akhir. Route di api/ hanya memanggil fungsi di
sini, tidak berisi logic sendiri.

Alur:
  1. terima FruitData (foto + berat + metadata)
  2. preprocessing -> segmentation -> size_estimator + color_analyzer
  3. grading.grader -> hitung score & grade
  4. bentuk GradingResult
  5. simpan foto mentah (opsional, storage/image_store)
  6. kirim hasil ke Vapor (integrations/vapor_client) -> Vapor simpan ke DB
     dan yang serve dashboard di iPad
  7. kirim hasil balik ke ESP32 (integrations/esp_client), kalau diaktifkan
  8. kembalikan GradingResult ke route buat direspon ke ESP32
"""

from app.models.fruit_data import FruitData
from app.models.grading_result import GradingResult

# TODO: import modul vision, grading, storage, integrations setelah siap


async def process(fruit_data: FruitData) -> GradingResult:
    raise NotImplementedError("Orchestration grading belum diimplementasikan")
