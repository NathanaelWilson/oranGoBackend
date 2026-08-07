"""
Preprocessing foto sebelum dianalisis: resize, denoise, koreksi cahaya.

Tujuannya supaya hasil segmentasi & analisis warna di modul lain lebih
stabil terlepas dari variasi pencahayaan kamera ESP-CAM.
"""

import numpy as np


def preprocess_image(image: np.ndarray) -> np.ndarray:
    """
    Terima raw image (BGR, dari cv2.imdecode) dan kembalikan versi
    yang sudah dibersihkan/dinormalisasi untuk diproses selanjutnya.

    TODO:
    - resize ke ukuran standar (biar konsisten dengan kalibrasi px/cm)
    - white balance / normalisasi pencahayaan
    - denoise ringan (misal cv2.fastNlMeansDenoisingColored)
    """
    raise NotImplementedError
