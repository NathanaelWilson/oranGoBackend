"""
Hitung persentase area buah yang berwarna oranye matang — dipakai sebagai
faktor "color" dalam grading (lihat app/grading/rules.py: score_color).
"""

import cv2
import numpy as np
from typing import List, Tuple

# Rentang HSV "oranye matang" — lebih sempit dari rentang segmentasi di
# segmentation.py (yang sengaja lebar supaya jeruk belum matang tetap
# ke-detect sebagai objek). Di sinilah kematangan warnanya benar-benar diukur.
LOWER_ORANGE_HSV = np.array([8, 100, 80])
UPPER_ORANGE_HSV = np.array([28, 255, 255])


def _orange_and_fruit_area(image: np.ndarray, fruit_mask: np.ndarray) -> Tuple[int, int]:
    """Hitung (orange_area, fruit_area) dalam pixel — dipakai calculate_orange_percentage()
    dan calculate_combined_orange_percentage()."""
    fruit_area = cv2.countNonZero(fruit_mask)
    if fruit_area == 0:
        return 0, 0

    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    orange_mask = cv2.inRange(hsv, LOWER_ORANGE_HSV, UPPER_ORANGE_HSV)

    # Batasi hitungan hanya ke dalam area buah, bukan seluruh frame
    orange_in_fruit = cv2.bitwise_and(orange_mask, orange_mask, mask=fruit_mask)
    orange_area = cv2.countNonZero(orange_in_fruit)

    return orange_area, fruit_area


def calculate_orange_percentage(image: np.ndarray, fruit_mask: np.ndarray) -> float:
    """
    Dari area buah (fruit_mask hasil segment_fruit()), hitung berapa persen
    pixel yang termasuk rentang warna oranye matang.

    Return 0.0 kalau area buah kosong (mask hasil segmentasi gagal / tidak
    ada objek terdeteksi) — supaya tidak division-by-zero dan konsisten
    dengan skor minimum di rules.score_color().
    """
    orange_area, fruit_area = _orange_and_fruit_area(image, fruit_mask)
    if fruit_area == 0:
        return 0.0

    return (orange_area / fruit_area) * 100


def calculate_combined_orange_percentage(
    images_and_masks: List[Tuple[np.ndarray, np.ndarray]]
) -> float:
    """
    Gabungkan persentase warna oranye dari beberapa foto sisi buah yang sama
    (misal 2 foto, sisi depan & belakang) jadi satu angka yang mewakili
    keseluruhan permukaan buah.

    Pakai area-weighted sum, BUKAN rata-rata persentase per-foto:
        total_orange_area / total_fruit_area * 100
    Supaya foto dengan area buah lebih besar (mis. framing lebih dekat)
    otomatis punya bobot lebih besar juga di hasil akhir, bukan disamaratakan
    dengan foto yang area buahnya kecil.

    Return 0.0 kalau total area buah dari semua foto kosong (semua segmentasi
    gagal).
    """
    total_orange_area = 0
    total_fruit_area = 0

    for image, fruit_mask in images_and_masks:
        orange_area, fruit_area = _orange_and_fruit_area(image, fruit_mask)
        total_orange_area += orange_area
        total_fruit_area += fruit_area

    if total_fruit_area == 0:
        return 0.0

    return (total_orange_area / total_fruit_area) * 100


def debug_color_analysis(image: np.ndarray, fruit_mask: np.ndarray, output_path: str) -> None:
    """
    Simpan gambar overlay ke `output_path`: area DALAM buah yang TIDAK
    terhitung sebagai oranye matang ditandai biru transparan -- buat cek
    visual kenapa persentase warna keluar rendah/tinggi dari yang
    diharapkan (misal karena rentang HSV kurang pas).
    """
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    orange_mask = cv2.inRange(hsv, LOWER_ORANGE_HSV, UPPER_ORANGE_HSV)
    orange_in_fruit = cv2.bitwise_and(orange_mask, orange_mask, mask=fruit_mask)
    not_orange_in_fruit = cv2.bitwise_and(fruit_mask, cv2.bitwise_not(orange_in_fruit))

    blue_layer = np.zeros_like(image)
    blue_layer[:, :] = (255, 0, 0)  # BGR: biru
    tinted = cv2.addWeighted(image, 0.5, blue_layer, 0.5, 0)

    overlay = image.copy()
    mask_bool = not_orange_in_fruit.astype(bool)
    overlay[mask_bool] = tinted[mask_bool]

    cv2.imwrite(output_path, overlay)
