"""
Simpan foto mentah/hasil proses ke disk lokal — berguna untuk audit dan
debugging algoritma vision (misal cek kenapa satu jeruk salah grade).

Ini penyimpanan sementara/lokal, bukan pengganti database Vapor.
"""

import os
from datetime import datetime, timezone
from app.config import settings


def save_raw_image(image_bytes: bytes, device_id: str) -> str:
    """
    Simpan foto mentah ke settings.RAW_IMAGE_DIR, kembalikan path file-nya.
    Return "" kalau SAVE_RAW_IMAGES=false (tidak menyimpan apa-apa).
    """
    if not settings.SAVE_RAW_IMAGES:
        return ""

    os.makedirs(settings.RAW_IMAGE_DIR, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    safe_device_id = "".join(c for c in device_id if c.isalnum() or c in ("-", "_")) or "unknown"
    filename = f"{timestamp}_{safe_device_id}.jpg"
    path = os.path.join(settings.RAW_IMAGE_DIR, filename)

    with open(path, "wb") as f:
        f.write(image_bytes)

    return path
