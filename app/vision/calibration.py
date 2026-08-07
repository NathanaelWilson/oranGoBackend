"""
Kalibrasi kamera: menentukan rasio pixel-ke-cm.

Dipakai sekali di awal setup (lihat scripts/calibrate_camera.py) untuk
dapat nilai statis PX_PER_CM di config, atau per-foto kalau ESP mengirim
reference_marker_diameter_cm di request.
"""

import numpy as np


def calibrate_from_reference(mask: np.ndarray, known_diameter_cm: float) -> float:
    """
    Hitung px_per_cm dari objek referensi yang ukuran aslinya diketahui.

    TODO:
    - cari diameter objek referensi dalam pixel dari mask
    - px_per_cm = diameter_pixel / known_diameter_cm
    """
    raise NotImplementedError
