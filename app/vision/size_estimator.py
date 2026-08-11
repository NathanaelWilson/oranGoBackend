"""
Estimasi ukuran (diameter) jeruk dari hasil segmentasi.

ALGORITMA, DUA TAHAP:

1. Diameter dalam PIXEL, dari luas mask.
   Dipakai "equivalent diameter": diameter lingkaran yang luasnya SAMA
   dengan luas area mask (d = 2 * sqrt(area / pi)). Dipilih dibanding
   cv2.minEnclosingCircle() karena itu gampang overestimate (ditentukan
   cuma oleh titik terjauh, jadi sensitif ke noise tepi), dan dibanding
   cv2.minAreaRect() yang bisa underestimate kalau bentuknya tidak
   simetris sempurna. Equivalent diameter mempertimbangkan SELURUH luas,
   jadi lebih stabil untuk bentuk yang mendekati bulat seperti jeruk.

2. Konversi pixel ke cm, pakai rasio kalibrasi PX_PER_CM:
       diameter_cm = diameter_px / PX_PER_CM

   PX_PER_CM didapat dari kalibrasi sekali di awal (lihat calibration.py
   dan scripts/calibrate_camera.py): foto objek dengan ukuran ASLI yang
   sudah diketahui (bisa jeruk itu sendiri yang diukur manual pakai
   penggaris/jangka sorong) pada posisi kamera yang SAMA dengan setup
   produksi, lalu:
       PX_PER_CM = diameter_objek_dalam_pixel / diameter_asli_cm

ASUMSI PENTING (perlu dijaga di setup fisik ESP32-CAM):
- Jarak kamera ke permukaan jeruk relatif KONSTAN antar sesi foto.
  Karena jeruk itu (mendekati) bola, siluetnya akan tetap berbentuk
  lingkaran dari sudut kamera manapun -- jadi kamera TIDAK WAJIB tegak
  lurus sempurna (top-down). Yang penting jaraknya konsisten.
- Kalau jarak kamera ke tray tetap tapi ukuran jeruk bervariasi cukup
  jauh, jeruk yang lebih besar otomatis sedikit lebih dekat ke kamera
  (permukaannya lebih tinggi), jadi akan sedikit overestimate ukurannya
  (efek parallax/perspektif). Efek ini mengecil kalau jarak kamera ke
  tray dibuat cukup jauh dibanding variasi tinggi jeruk -- tidak perlu
  dikoreksi secara matematis untuk sistem grading (bukan pengukuran
  presisi tinggi), cukup dijaga secara fisik.
"""

import cv2
import numpy as np

from app.vision.segmentation import get_fruit_contour


def calculate_diameter_px(mask: np.ndarray) -> float:
    """
    Hitung equivalent diameter (dalam pixel) dari mask hasil segmentasi.
    Return 0.0 kalau mask kosong (tidak ada jeruk terdeteksi).
    """
    contour = get_fruit_contour(mask)
    if contour is None:
        return 0.0
    area = cv2.contourArea(contour)
    return 2 * np.sqrt(area / np.pi)


def estimate_diameter_cm(mask: np.ndarray, px_per_cm: float) -> float:
    """
    Konversi diameter dari mask (pixel) ke cm, pakai rasio kalibrasi
    px_per_cm (lihat app.config.settings.PX_PER_CM, atau hasil
    scripts/calibrate_camera.py).

    Raise ValueError kalau px_per_cm tidak valid (<=0) -- ini indikasi
    kalibrasi belum dilakukan/salah setup, sebaiknya gagal keras daripada
    diam-diam menghasilkan angka yang salah.
    """
    if px_per_cm <= 0:
        raise ValueError(
            f"px_per_cm harus > 0, dapat {px_per_cm}. "
            "Cek hasil kalibrasi (scripts/calibrate_camera.py) atau "
            "CAMERA_CALIBRATION_PX_PER_CM di .env"
        )
    diameter_px = calculate_diameter_px(mask)
    return diameter_px / px_per_cm