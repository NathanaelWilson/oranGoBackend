"""
Kontrak data yang dikembalikan backend ke ESP32 setelah proses grading.
"""

from pydantic import BaseModel
from typing import Optional


class GradeResponse(BaseModel):
    grade: str  # "A" / "B" / "C" / "Edible" / "Reject"
    score: float  # skor weighted mentah, sebelum dibulatkan ke grade
    diameter_cm: float
    orange_percentage: float
    weight_grams: float
    action: Optional[str] = None  # misal "sort_bin_3", buat ESP trigger aktuator