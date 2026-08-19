"""
Test calculate_solidity() dengan bentuk sintetis (bukan foto asli), buat
validasi bahwa SOLIDITY_WARNING_THRESHOLD (sinyal kualitas jeruk asli) dan
SOLIDITY_REJECT_THRESHOLD (sinyal "bukan jeruk sama sekali", lihat
app/services/grading_service.py) benar-benar memisahkan bentuk cembung/bulat
dari bentuk yang banyak cekungan (mis. bentuk tangan berjari).

CATATAN: ini bukan validasi lapangan (belum ada foto tangan/objek non-jeruk
asli, lihat app/vision/segmentation.py) -- cuma memastikan logic & nilai
threshold konsisten secara matematis terhadap bentuk yang jelas berbeda.
"""

import cv2
import numpy as np

from app.vision.segmentation import (
    calculate_solidity,
    SOLIDITY_WARNING_THRESHOLD,
    SOLIDITY_REJECT_THRESHOLD,
)

_ORANGE_BGR = (0, 128, 255)  # dalam rentang LOWER_FRUIT_HSV..UPPER_FRUIT_HSV


def test_round_shape_solidity_above_warning_threshold():
    """Lingkaran (proxy jeruk asli, bentuk bulat sempurna) -- solidity harus tinggi."""
    image = np.zeros((400, 400, 3), dtype=np.uint8)
    cv2.circle(image, (200, 200), 150, _ORANGE_BGR, -1)

    solidity = calculate_solidity(image)

    assert solidity >= SOLIDITY_WARNING_THRESHOLD


def test_cross_shape_solidity_below_reject_threshold():
    """
    Bentuk plus/silang kurus (proxy tangan -- banyak cekungan dalam terhadap
    convex hull-nya) -- solidity harus jatuh di bawah SOLIDITY_REJECT_THRESHOLD,
    supaya grading_service.process_grading() menolaknya sebelum grading.
    """
    image = np.zeros((400, 400, 3), dtype=np.uint8)
    cv2.rectangle(image, (180, 30), (220, 370), _ORANGE_BGR, -1)
    cv2.rectangle(image, (30, 180), (370, 220), _ORANGE_BGR, -1)

    solidity = calculate_solidity(image)

    assert solidity < SOLIDITY_REJECT_THRESHOLD


def test_no_contour_found_returns_zero_solidity():
    """Frame kosong (tidak ada objek ke-threshold sama sekali) -- solidity 0.0, otomatis di bawah reject threshold."""
    image = np.zeros((400, 400, 3), dtype=np.uint8)

    solidity = calculate_solidity(image)

    assert solidity == 0.0
    assert solidity < SOLIDITY_REJECT_THRESHOLD
