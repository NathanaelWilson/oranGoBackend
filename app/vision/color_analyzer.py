"""
Analisis persentase warna orange pada permukaan jeruk (dibatasi area mask
hasil segmentasi, supaya background tidak ikut dihitung).
"""

import numpy as np


def calculate_orange_percentage(image: np.ndarray, mask: np.ndarray) -> float:
    """
    Terima image asli + mask area jeruk, kembalikan persentase piksel
    yang tergolong "orange" terhadap total piksel jeruk (0-100).

    TODO:
    - convert ke HSV
    - definisikan rentang hue untuk "orange matang" vs "hijau/belum matang"
    - hitung rasio piksel orange terhadap total piksel di dalam mask
    """
    raise NotImplementedError
