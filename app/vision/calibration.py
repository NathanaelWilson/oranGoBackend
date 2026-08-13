"""
Kalibrasi kamera: menentukan rasio pixel-ke-cm (PX_PER_CM).

Dua cara pakai fungsi di sini:

1. KALIBRASI STATIS (direkomendasikan untuk rig ESP32-CAM dengan posisi
   kamera tetap): dilakukan SEKALI di awal setup lewat
   scripts/calibrate_camera.py -- foto objek dengan ukuran asli yang
   sudah diketahui (bisa jeruk itu sendiri, diukur manual pakai
   penggaris/jangka sorong) di posisi kamera yang sama dengan produksi.
   Hasilnya disimpan sebagai CAMERA_CALIBRATION_PX_PER_CM di .env, lalu
   dipakai terus untuk semua foto berikutnya lewat app.config.settings.

2. KALIBRASI PER-FOTO (opsional): kalau ESP mengirim
   reference_marker_diameter_cm di request (ada objek referensi ukuran
   diketahui yang ikut difoto bareng jeruk), calibrate_from_reference()
   bisa dipakai untuk menghitung px_per_cm khusus foto itu -- lebih
   presisi kalau jarak kamera-objek bisa berubah-ubah, tapi butuh setup
   tambahan (taruh objek referensi di setiap foto).

Untuk mulai, opsi 1 (statis) sudah cukup -- opsi 2 baru relevan kalau
nanti ternyata jarak kamera ke jeruk tidak konsisten di rig fisiknya.
"""

import cv2
import numpy as np

# PENTING: pakai measurements.py (min-enclosing-circle), BUKAN
# size_estimator.py (equivalent-diameter) -- ini yang benar-benar dipakai
# app.services.grading_service.process_grading() di produksi lewat
# calculate_diameter_cm(). Kalibrasi harus pakai metode ukur yang SAMA
# dengan yang dipakai saat grading, kalau tidak PX_PER_CM yang dihasilkan
# tidak valid untuk foto produksi (lihat 04-Research/Grading Algorithm
# Simulation.md / diskusi kalibrasi 2026-08-13 di Obsidian vault).
from app.vision.measurements import calculate_diameter_px


def calibrate_px_per_cm(mask: np.ndarray, known_diameter_cm: float) -> float:
    """
    Hitung PX_PER_CM dari satu foto kalibrasi: mask hasil segmentasi
    objek yang diameter ASLI-nya sudah diketahui (known_diameter_cm).

    Dipakai baik untuk kalibrasi statis (objek = jeruk yang diukur
    manual) maupun sebagai basis calibrate_from_reference() di bawah.
    """
    if known_diameter_cm <= 0:
        raise ValueError(f"known_diameter_cm harus > 0, dapat {known_diameter_cm}")

    diameter_px = calculate_diameter_px(mask)
    if diameter_px == 0:
        raise ValueError("Tidak ada objek terdeteksi di mask -- cek hasil segmentasi dulu")

    return diameter_px / known_diameter_cm


def calibrate_from_reference(mask: np.ndarray, known_diameter_cm: float) -> float:
    """
    Alias dari calibrate_px_per_cm(), dipakai saat sumber mask-nya adalah
    objek referensi (bukan jeruk yang mau digrading) di dalam frame yang
    sama. Dipisah namanya dari calibrate_px_per_cm() supaya jelas di
    grading_service.py mana yang dipakai untuk kalibrasi per-foto.

    TODO kalau nanti dipakai: butuh cara memisahkan mask objek referensi
    dari mask jeruk itu sendiri kalau keduanya ada di satu frame yang
    sama (segment_fruit() saat ini cuma ambil contour terbesar -- perlu
    logic tambahan untuk pilih objek referensi vs jeruk).
    """
    return calibrate_px_per_cm(mask, known_diameter_cm)