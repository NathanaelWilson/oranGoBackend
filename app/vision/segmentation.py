"""
Segmentasi: memisahkan area jeruk dari background di foto.

Non-ML — pakai pendekatan classical CV, misal thresholding di HSV
(saturasi/hue) + contour detection, bukan model deteksi objek.
"""

import numpy as np


def segment_fruit(image: np.ndarray) -> np.ndarray:
    """
    Terima image yang sudah di-preprocess, kembalikan mask biner
    (foreground = jeruk, background = 0) atau bounding contour-nya.

    TODO:
    - convert ke HSV
    - threshold berdasarkan rentang hue/saturasi jeruk
    - morphological ops (open/close) buat bersihkan noise mask
    - ambil contour terbesar sebagai objek jeruk
    """
    raise NotImplementedError
