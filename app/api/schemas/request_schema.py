"""
Kontrak data yang dikirim ESP32 ke endpoint /grade (bagian "metadata").

Foto dikirim terpisah sebagai file di multipart form, bukan di sini.
"""

from pydantic import BaseModel
from typing import Optional


class GradeRequestMetadata(BaseModel):
    device_id: str
    batch_id: Optional[str] = None
    timestamp: str  # ISO 8601, misal "2026-08-07T10:15:00Z"
    weight_grams: float

    # Opsional, bantu kalibrasi ukuran per-foto kalau ada objek referensi di frame
    reference_marker_diameter_cm: Optional[float] = None
