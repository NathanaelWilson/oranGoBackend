"""
Orchestration layer: satu-satunya tempat yang tahu urutan lengkap proses
grading dari awal sampai akhir. Route di api/ hanya memanggil process()
di sini, tidak berisi logic sendiri.

Alur:
  1. cek kualitas segmentasi (solidity) SEBELUM lanjut -- kalau rendah,
     gagal cepat (fail fast) daripada menghasilkan ukuran yang salah
  2. segmentasi -> mask
  3. hitung diameter (px_per_cm dari kalibrasi statis, atau dari
     reference_marker kalau ESP mengirimkannya di request)
  4. hitung persentase warna orange
  5. hitung weighted score & grade (weight_grams dari request ESP32 asli,
     BUKAN dummy lagi -- dummy cuma dipakai di scripts/test_grader.py)
  6. bentuk & kembalikan GradingResult

Penyimpanan foto mentah & pengiriman ke Vapor/ESP32 balik SENGAJA belum
dipanggil di sini -- itu langkah integrasi terpisah setelah kontrak API
Vapor disepakati. Lihat komentar TODO di bagian bawah process().
"""

from app.config import settings
from app.models.fruit_data import FruitData
from app.models.grading_result import GradingResult
from app.vision.segmentation import (
    segment_fruit,
    get_fruit_contour,
    calculate_solidity,
    SOLIDITY_WARNING_THRESHOLD,
)
from app.vision.color_analyzer import calculate_orange_percentage
from app.vision.size_estimator import estimate_diameter_cm
from app.vision.calibration import calibrate_from_reference
from app.grading.grader import grade_fruit
from app.utils.logger import get_logger

logger = get_logger(__name__)


class NoFruitDetectedError(Exception):
    """Tidak ada jeruk yang terdeteksi sama sekali di foto."""


class LowSegmentationQualityError(Exception):
    """
    Segmentasi menghasilkan sesuatu, tapi bentuknya mencurigakan (solidity
    rendah) -- indikasi kuat reflection/shadow ikut terbaca (lihat
    app.vision.segmentation). Lebih baik ditolak di sini daripada
    menghasilkan grade yang salah dari ukuran yang salah.
    """

    def __init__(self, solidity: float):
        self.solidity = solidity
        super().__init__(f"Solidity segmentasi rendah: {solidity:.3f}")


async def process(fruit_data: FruitData) -> GradingResult:
    solidity = calculate_solidity(fruit_data.image)
    if solidity < SOLIDITY_WARNING_THRESHOLD:
        logger.warning(
            f"[{fruit_data.device_id}] Solidity rendah ({solidity:.3f}), "
            "menolak foto ini -- kemungkinan reflection/shadow ikut terbaca."
        )
        raise LowSegmentationQualityError(solidity)

    mask = segment_fruit(fruit_data.image)
    contour = get_fruit_contour(mask)
    if contour is None:
        logger.warning(f"[{fruit_data.device_id}] Tidak ada jeruk terdeteksi di foto.")
        raise NoFruitDetectedError("Tidak ada jeruk terdeteksi di foto ini")

    if fruit_data.reference_marker_diameter_cm:
        px_per_cm = calibrate_from_reference(mask, fruit_data.reference_marker_diameter_cm)
    else:
        px_per_cm = settings.PX_PER_CM

    diameter_cm = estimate_diameter_cm(mask, px_per_cm)
    orange_percentage = calculate_orange_percentage(fruit_data.image, mask)

    # weight_grams di sini adalah data ASLI dari load cell (lewat ESP32),
    # bukan dummy -- dummy cuma dipakai di scripts/test_grader.py untuk
    # testing sebelum hardware siap.
    grading = grade_fruit(diameter_cm, orange_percentage, fruit_data.weight_grams)

    result = GradingResult(
        device_id=fruit_data.device_id,
        batch_id=fruit_data.batch_id,
        timestamp=fruit_data.timestamp,
        diameter_cm=grading["diameter_cm"],
        orange_percentage=grading["orange_percentage"],
        weight_grams=grading["weight_grams"],
        score=grading["score"],
        grade=grading["grade"],
    )

    logger.info(
        f"[{fruit_data.device_id}] Grading selesai: grade={result.grade} "
        f"score={result.score} diameter={result.diameter_cm}cm "
        f"orange={result.orange_percentage}% berat={result.weight_grams}g"
    )

    # TODO: simpan foto mentah lewat app.storage.image_store kalau
    #       settings.SAVE_RAW_IMAGES -- untuk audit/debug
    # TODO: kirim result ke Vapor lewat app.integrations.vapor_client --
    #       nanti setelah kontrak API Vapor (endpoint, format, auth)
    #       disepakati
    # TODO: kirim balik ke ESP32 lewat app.integrations.esp_client kalau
    #       settings.ESP_CALLBACK_ENABLED (untuk trigger aktuator sortir)

    return result