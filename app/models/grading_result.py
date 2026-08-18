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
    # int -- FK ke tabel `batch` di Vapor (lihat ERD_OranGo.svg), bukan
    # string bebas. None kalau Vapor gagal dihubungi / belum ada batch aktif
    # (lihat app.services.batch_state.get_active_batch_id -- di-set lewat
    # POST /batch/activate saat operator klik Start di iPad).
    batch_id: Optional[int]
    timestamp: str

    diameter_cm: float
    orange_percentage: float
    weight_grams: float

    factor_scores: Dict[str, FactorScore]
    final_score: float   # total weighted_score semua faktor, 0.0 - 1.0
    grade: int             # 1 (terbaik) - 5 (terendah)

    image_paths: List[str] = field(default_factory=list)  # path 2 foto mentah tersimpan lokal (side1/side2), kalau ada

    # Hasil calculate_solidity() (app.vision.segmentation) -- dipetakan ke
    # kolom `bentuk_wajar` (boolean) di tabel hasil_sortir Vapor. None kalau
    # belum dihitung (misal dipanggil lewat grade_fruit() versi ringkas).
    shape_normal: Optional[bool] = None

    def to_dict(self) -> dict:
        """
        Serialisasi ke dict polos, skema INTERNAL (bukan skema Vapor) --
        dipakai untuk response HTTP ke ESP32-CAM (lewat GradeResponse) dan
        debugging/logging. Field lebih kaya dari yang dikirim ke Vapor
        (termasuk breakdown `factors` yang tidak ada kolomnya di
        hasil_sortir).

        Untuk payload yang benar-benar dikirim ke Vapor, lihat
        vapor_client.send_grading_result() -- itu bikin dict sendiri sesuai
        skema tabel `hasil_sortir` (ERD_OranGo.svg), BUKAN reuse method ini.
        """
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
            "shape_normal": self.shape_normal,
        }
