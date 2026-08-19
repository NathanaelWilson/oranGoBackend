"""
Segmentasi buah dari background: cari kontur objek utama (jeruk) di frame
memakai threshold warna HSV + morphology, murni classic CV (non-ML).

Rentang HSV di sini sengaja lebar (mencakup hijau-kuning-oranye) supaya
jeruk yang belum matang penuh tetap ter-segmentasi sebagai objek — warna
"matang"-nya sendiri baru dihitung terpisah di color_analyzer.py.
"""

import cv2
import numpy as np
from typing import Optional

# Rentang HSV OpenCV (H: 0-179, S/V: 0-255) untuk kulit jeruk secara umum.
LOWER_FRUIT_HSV = np.array([5, 60, 60])
UPPER_FRUIT_HSV = np.array([45, 255, 255])

_MORPH_KERNEL = np.ones((5, 5), np.uint8)

# Solidity = luas kontur / luas convex hull-nya. Jeruk asli (bentuknya
# cembung & bulat) solidity-nya mendekati 1.0. Solidity yang jauh di
# bawah ini biasanya tanda ada reflection/shadow yang ikut ke-threshold
# warna, bikin tepi mask jadi tidak rata (cekung di beberapa titik) --
# indikasi hasil diameter/warna berikutnya berpotensi tidak akurat.
#
# CATATAN: ini sinyal KUALITAS untuk jeruk asli (dipetakan ke kolom
# bentuk_wajar), BUKAN identitas objek. Jeruk asli dengan blush/cacat
# ringan wajar turun sampai ~0.85-0.90 -- jangan dipakai buat menolak
# objek non-jeruk (lihat SOLIDITY_REJECT_THRESHOLD di bawah, threshold
# terpisah untuk itu).
SOLIDITY_WARNING_THRESHOLD = 0.90

# Solidity SANGAT rendah (jauh di bawah SOLIDITY_WARNING_THRESHOLD) berarti
# kontur yang ke-threshold warna bentuknya tidak menyerupai objek bulat sama
# sekali -- misal tangan (jari-jari bikin banyak cekungan dalam terhadap
# convex hull-nya), bukan cuma jeruk dengan cacat kulit. Dipakai
# grading_service.py buat menolak sesi grading SEBELUM masuk perhitungan
# skor, supaya tidak menghasilkan grade/kirim ke Vapor untuk objek yang
# bukan jeruk.
#
# ASUMSI AWAL (2026-08-19), BELUM dikalibrasi dengan sampel foto tangan/objek
# random asli -- baru divalidasi lewat bentuk sintetis (lihat
# tests/test_vision/test_segmentation.py). Sesuaikan angkanya begitu ada
# data lapangan (foto tangan/objek bukan-jeruk yang salah/benar ke-reject).
SOLIDITY_REJECT_THRESHOLD = 0.55


def _find_raw_fruit_contour(image: np.ndarray) -> Optional[np.ndarray]:
    """
    Kontur mentah dari threshold warna saja (belum di-hull) -- dipakai
    baik oleh segment_fruit() maupun calculate_solidity(), supaya sinyal
    solidity tetap dihitung dari bentuk asli sebelum "diperbaiki" hull.
    """
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    raw_mask = cv2.inRange(hsv, LOWER_FRUIT_HSV, UPPER_FRUIT_HSV)

    # Bersihkan noise kecil & tutup lubang kecil di dalam mask
    cleaned = cv2.morphologyEx(raw_mask, cv2.MORPH_OPEN, _MORPH_KERNEL)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, _MORPH_KERNEL)

    return get_fruit_contour(cleaned)


def segment_fruit(image: np.ndarray) -> np.ndarray:
    """
    Kembalikan binary mask (nilai 0/255) berukuran sama dengan `image`,
    berisi area buah utama saja.

    Mask diisi dari convex hull kontur warna (bukan kontur mentah): kulit
    jeruk yang kena blush/busuk (coklat, hitam, dll) sering di luar
    rentang HSV di atas, bikin "notch" cekung di pinggir kontur mentah.
    Karena jeruk asli bentuknya cembung/bulat, notch itu ditutup pakai
    convex hull -- supaya area blush tetap terhitung sebagai bagian buah
    (lalu ditandai "bukan oranye matang" oleh color_analyzer.py), bukan
    malah hilang dari mask sama sekali dan tidak terhitung sebagai cacat.
    """
    contour = _find_raw_fruit_contour(image)
    mask = np.zeros(image.shape[:2], dtype=np.uint8)
    if contour is not None:
        hull = cv2.convexHull(contour)
        cv2.drawContours(mask, [hull], -1, 255, thickness=cv2.FILLED)
    return mask


def get_fruit_contour(mask: np.ndarray) -> Optional[np.ndarray]:
    """
    Ambil kontur terbesar dari binary mask (dipakai size_estimator.py
    untuk hitung diameter, dan calculate_solidity()/debug_segmentation()
    di bawah). Return None kalau mask kosong / tidak ada kontur.
    """
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    return max(contours, key=cv2.contourArea)


def calculate_solidity(image: np.ndarray) -> float:
    """
    Hitung solidity kontur jeruk yang ditemukan: rasio luas kontur
    mentah (sebelum di-hull) terhadap luas convex hull-nya (0.0 - 1.0).

    Sengaja pakai kontur mentah (bukan output segment_fruit(), yang
    sudah di-hull dan solidity-nya jadi selalu ~1.0) -- supaya tetap
    jadi sinyal kualitas segmentasi yang berarti sebelum hasil diameter/
    warna dipakai lebih lanjut. Lihat SOLIDITY_WARNING_THRESHOLD.
    Return 0.0 kalau tidak ada jeruk terdeteksi sama sekali.

    Catatan: notch akibat blush/cacat warna (lihat segment_fruit()) juga
    akan menurunkan solidity di sini -- ini disengaja, karena blush yang
    luas memang tanda kualitas kulit yang perlu diperhatikan, bukan cuma
    reflection/shadow.
    """
    contour = _find_raw_fruit_contour(image)
    if contour is None:
        return 0.0

    contour_area = cv2.contourArea(contour)
    hull_area = cv2.contourArea(cv2.convexHull(contour))
    if hull_area == 0:
        return 0.0
    return contour_area / hull_area


def debug_segmentation(image: np.ndarray, output_path: str) -> None:
    """
    Simpan gambar overlay (kontur hijau + bounding box merah) ke
    `output_path`, buat cek visual apakah mask segmentasi sudah pas
    menutupi jeruk atau malah ikut kebawa background/reflection.
    """
    mask = segment_fruit(image)
    contour = get_fruit_contour(mask)

    overlay = image.copy()
    if contour is not None:
        cv2.drawContours(overlay, [contour], -1, (0, 255, 0), 2)
        x, y, w, h = cv2.boundingRect(contour)
        cv2.rectangle(overlay, (x, y), (x + w, y + h), (0, 0, 255), 2)

    cv2.imwrite(output_path, overlay)
