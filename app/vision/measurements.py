"""
Ukur diameter buah (cm) dari mask hasil segmentasi (segmentation.py),
pakai kalibrasi px-ke-cm statis dari settings.PX_PER_CM.
"""

import cv2
import numpy as np
from typing import Optional

from app.vision.segmentation import get_fruit_contour


def calculate_diameter_px(mask: np.ndarray) -> float:
    """
    Hitung diameter buah dalam pixel dari mask hasil segmentasi, pakai
    enclosing circle (lingkaran terkecil yang membungkus kontur terbesar).
    Return 0.0 kalau mask kosong (segmentasi gagal, tidak ada objek).
    """
    contour = get_fruit_contour(mask)
    if contour is None:
        return 0.0
    (_, _), radius = cv2.minEnclosingCircle(contour)
    return radius * 2


def calculate_diameter_cm(
    mask: np.ndarray,
    px_per_cm: float,
    reference_marker_diameter_cm: Optional[float] = None,
) -> float:
    """
    Konversi diameter pixel ke cm pakai kalibrasi px_per_cm statis
    (settings.PX_PER_CM, lihat app/config.py).

    TODO: kalau reference_marker_diameter_cm dikirim ESP (ada objek
    referensi ukuran tetap di frame), deteksi marker tsb di gambar dan
    hitung ratio px/cm dinamis per-foto dari situ — akan lebih akurat
    daripada kalibrasi statis kalau jarak kamera-buah bervariasi. Untuk
    sekarang parameter ini belum dipakai (butuh algoritma deteksi marker
    terpisah), selalu fallback ke px_per_cm statis.
    """
    if px_per_cm <= 0:
        raise ValueError("px_per_cm harus > 0 — cek settings.PX_PER_CM di .env")

    diameter_px = calculate_diameter_px(mask)
    return diameter_px / px_per_cm
