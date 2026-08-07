"""
Estimasi ukuran (diameter) jeruk dari hasil segmentasi.

Konversi dari pixel ke cm memakai rasio kalibrasi (lihat calibration.py
dan app.config.settings.PX_PER_CM), atau memakai reference_marker kalau
tersedia di request.
"""

import numpy as np


def estimate_diameter_cm(mask: np.ndarray, px_per_cm: float) -> float:
    """
    Terima mask biner hasil segmentasi + rasio kalibrasi,
    kembalikan estimasi diameter jeruk dalam cm.

    TODO:
    - cari bounding circle / ellipse dari contour terbesar di mask
    - konversi diameter dalam pixel ke cm pakai px_per_cm
    """
    raise NotImplementedError
