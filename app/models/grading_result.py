"""
Representasi internal hasil akhir satu sesi grading.

Dipakai sebagai bentuk data yang dikirim ke Vapor maupun dikembalikan
ke ESP32 (masing-masing lewat integrations/).
"""

from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class GradingResult:
    device_id: str
    batch_id: Optional[str]
    timestamp: str
    diameter_cm: float
    orange_percentage: float
    weight_grams: float
    score: float
    grade: str  # "A" / "B" / "C" / "Edible" / "Reject"

    def to_dict(self) -> dict:
        return asdict(self)