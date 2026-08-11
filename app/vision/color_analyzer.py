"""
Analisis persentase warna orange pada permukaan jeruk.

Dibatasi ke area mask hasil segmentasi (dari segmentation.py) supaya
background tidak ikut terhitung -- hanya piksel milik jeruk yang dinilai.

Pendekatan: threshold hue di HSV. Dari observasi ke foto contoh, jeruk
matang penuh punya hue sekitar 10-20 (skala OpenCV 0-179). Rentang
ORANGE_HUE_MIN/MAX dilebarkan sedikit (5-25) untuk toleransi variasi
warna alami dan noise kamera, tapi masih cukup sempit untuk membedakan
dari hijau (hue ~35-85) kalau nanti perlu deteksi jeruk belum matang.
"""

import cv2
import numpy as np

ORANGE_HUE_MIN = 5
ORANGE_HUE_MAX = 25


def calculate_orange_percentage(image: np.ndarray, mask: np.ndarray) -> float:
    """
    Terima image asli (BGR) + mask area jeruk (dari segment_fruit),
    kembalikan persentase piksel "orange" terhadap total piksel jeruk
    di dalam mask (0-100).

    Kembalikan 0.0 kalau mask kosong (tidak ada jeruk terdeteksi) --
    pemanggil (grading_service) sebaiknya menganggap ini kasus gagal,
    bukan skor warna 0 yang valid.
    """
    total_fruit_pixels = int(np.count_nonzero(mask))
    if total_fruit_pixels == 0:
        return 0.0

    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    orange_pixel_mask = cv2.inRange(
        hsv,
        (ORANGE_HUE_MIN, 0, 0),
        (ORANGE_HUE_MAX, 255, 255),
    )

    # Batasi cuma ke piksel yang juga bagian dari jeruk (irisan dengan mask)
    orange_within_fruit = cv2.bitwise_and(orange_pixel_mask, mask)
    orange_pixels = int(np.count_nonzero(orange_within_fruit))

    return orange_pixels / total_fruit_pixels * 100


def debug_color_analysis(image: np.ndarray, mask: np.ndarray, output_path: str) -> None:
    """
    Utility debug: highlight piksel di dalam mask yang TIDAK terhitung
    "orange" (misal area hijau/belum matang, bercak gelap, tangkai)
    dengan warna biru, biar gampang dicek visual apakah ORANGE_HUE_MIN/
    MAX perlu di-tuning.

    Tidak dipakai di alur produksi -- murni alat bantu development.
    """
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    orange_pixel_mask = cv2.inRange(
        hsv,
        (ORANGE_HUE_MIN, 0, 0),
        (ORANGE_HUE_MAX, 255, 255),
    )
    orange_within_fruit = cv2.bitwise_and(orange_pixel_mask, mask)
    non_orange_within_fruit = cv2.bitwise_and(cv2.bitwise_not(orange_pixel_mask), mask)

    overlay = image.copy()
    overlay[non_orange_within_fruit == 255] = (255, 0, 0)  # biru = bukan orange
    blended = cv2.addWeighted(image, 0.5, overlay, 0.5, 0)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        largest = max(contours, key=cv2.contourArea)
        cv2.drawContours(blended, [largest], -1, (0, 0, 255), 8)

    cv2.imwrite(output_path, blended)