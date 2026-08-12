"""
Preprocessing foto sebelum dianalisis: resize, denoise, koreksi cahaya.

Tujuannya supaya hasil segmentasi & analisis warna di modul lain lebih
stabil terlepas dari variasi pencahayaan kamera ESP-CAM.
"""

import cv2
import numpy as np

# Ukuran standar (width, height) setelah resize. PENTING: kalibrasi
# settings.PX_PER_CM (app/config.py) harus dilakukan pada resolusi ini —
# kalau ukuran standar berubah, kalibrasi ulang scripts/calibrate_camera.py.
STANDARD_SIZE = (800, 800)


def preprocess_image(image: np.ndarray) -> np.ndarray:
    """
    Terima raw image (BGR, dari cv2.imdecode) dan kembalikan versi
    yang sudah dibersihkan/dinormalisasi untuk diproses selanjutnya.

    Langkah:
    1. Resize ke STANDARD_SIZE, konsisten dengan kalibrasi px/cm
    2. Denoise ringan (fastNlMeansDenoisingColored)
    3. Koreksi cahaya lewat CLAHE di channel L (ruang warna LAB), supaya
       segmentasi & analisis warna tidak terlalu sensitif terhadap
       variasi pencahayaan kamera ESP-CAM
    """
    if image is None or image.size == 0:
        raise ValueError("preprocess_image menerima gambar kosong/None")

    resized = cv2.resize(image, STANDARD_SIZE, interpolation=cv2.INTER_AREA)
    denoised = cv2.fastNlMeansDenoisingColored(resized, None, 10, 10, 7, 21)

    lab = cv2.cvtColor(denoised, cv2.COLOR_BGR2LAB)
    l_channel, a_channel, b_channel = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_channel = clahe.apply(l_channel)
    balanced = cv2.merge((l_channel, a_channel, b_channel))

    return cv2.cvtColor(balanced, cv2.COLOR_LAB2BGR)
