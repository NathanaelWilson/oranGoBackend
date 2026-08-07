"""
Simpan foto mentah/hasil proses ke disk lokal — berguna untuk audit dan
debugging algoritma vision (misal cek kenapa satu jeruk salah grade).

Ini penyimpanan sementara/lokal, bukan pengganti database Vapor.
"""

import os
from datetime import datetime
from app.config import settings


def save_raw_image(image_bytes: bytes, device_id: str) -> str:
    """
    Simpan foto mentah ke settings.RAW_IMAGE_DIR, kembalikan path file-nya.

    TODO:
    - buat nama file yang unik (timestamp + device_id)
    - pastikan folder tujuan ada (os.makedirs(..., exist_ok=True))
    """
    if not settings.SAVE_RAW_IMAGES:
        return ""
    raise NotImplementedError
