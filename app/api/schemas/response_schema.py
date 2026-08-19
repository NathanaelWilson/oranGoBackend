"""
Kontrak response endpoint POST /grade — dikembalikan sebagai HTTP response
ke ESP32 (dan bentuk yang sama juga dikirim ke Vapor lewat vapor_client.py).
"""

from pydantic import BaseModel
from typing import Optional, Dict, List


class FactorScoreResponse(BaseModel):
    raw_value: float
    score: float
    weight: float
    weighted_score: float


class GradeResponse(BaseModel):
    device_id: str
    batch_id: Optional[int] = None
    timestamp: str

    diameter_cm: float
    orange_percentage: float
    weight_grams: float

    final_score: float
    grade: int
    factors: Dict[str, FactorScoreResponse]

    image_paths: List[str] = []
