"""
Struktur data hasil akhir grading — dikirim ke Vapor, ESP32 (opsional),
dan dipakai sebagai response endpoint /grade.
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, List


@dataclass
class FactorScore:
    """Skor satu faktor (size/color/weight) sebelum & sesudah dikali bobot."""

    raw_value: float       # nilai mentah, misal diameter_cm / orange_pct / weight_grams
    score: float            # hasil normalisasi rules.py, rentang 0.0 - 1.0
    weight: float            # bobot faktor ini, dari grading/weights.py
    weighted_score: float     # score * weight


@dataclass
class GradingResult:
    device_id: str
    batch_id: Optional[str]
    timestamp: str

    diameter_cm: float
    orange_percentage: float
    weight_grams: float

    factor_scores: Dict[str, FactorScore]
    final_score: float   # total weighted_score semua faktor, 0.0 - 1.0
    grade: int             # 1 (terbaik) - 5 (terendah)

    image_paths: List[str] = field(default_factory=list)  # path 2 foto mentah tersimpan lokal (side1/side2), kalau ada

    def to_dict(self) -> dict:
        """Serialisasi ke dict polos — dipakai untuk kirim ke Vapor/ESP32 & response API."""
        return {
            "device_id": self.device_id,
            "batch_id": self.batch_id,
            "timestamp": self.timestamp,
            "diameter_cm": round(self.diameter_cm, 2),
            "orange_percentage": round(self.orange_percentage, 2),
            "weight_grams": self.weight_grams,
            "final_score": round(self.final_score, 4),
            "grade": self.grade,
            "factors": {
                name: {
                    "raw_value": round(fs.raw_value, 2),
                    "score": round(fs.score, 4),
                    "weight": fs.weight,
                    "weighted_score": round(fs.weighted_score, 4),
                }
                for name, fs in self.factor_scores.items()
            },
            "image_paths": self.image_paths,
        }
