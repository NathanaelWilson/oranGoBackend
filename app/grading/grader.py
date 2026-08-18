"""
Algoritma weighted scoring: gabungkan skor per-faktor (app/grading/rules.py)
dengan bobotnya (app/grading/weights.py) jadi satu final_score, lalu petakan
ke grade akhir 1-5.

Ini satu-satunya tempat yang menggabungkan rules + weights — kalau mau ubah
cara penggabungannya (misal ganti dari weighted-average ke pendekatan lain),
cukup ubah di sini tanpa sentuh rules.py atau weights.py.
"""

from typing import List, Optional

from app.grading.weights import WEIGHTS
from app.grading import rules
from app.models.grading_result import FactorScore, GradingResult
from app.models.threshold_config import ThresholdConfig

# Validasi cepat: total bobot idealnya 1.0 supaya final_score tetap di
# rentang 0.0 - 1.0 dan konsisten dengan GRADE_BOUNDARIES di rules.py.
if abs(sum(WEIGHTS.values()) - 1.0) > 1e-6:
    raise ValueError(
        f"Total WEIGHTS di app/grading/weights.py harus = 1.0, sekarang {sum(WEIGHTS.values())}"
    )

# Fungsi normalisasi per-faktor, key-nya harus cocok dengan key di WEIGHTS
_SCORE_FUNCTIONS = {
    "size": rules.score_size,
    "color": rules.score_color,
    "weight": rules.score_weight,
}


def _score_and_grade(
    diameter_cm: float,
    orange_percentage: float,
    weight_grams: float,
    thresholds: Optional[ThresholdConfig] = None,
):
    """
    Inti perhitungan (dipakai calculate_grade() & grade_fruit() di bawah):
    normalisasi tiap faktor -> kali bobot -> jumlahkan -> petakan ke grade,
    lalu terapkan weakest-link override supaya satu faktor yang sangat/cukup
    buruk tidak bisa "disembunyikan" oleh dua faktor lain yang bagus (lihat
    rules.cap_grade_from_weakest_factor dan Obsidian:
    04-Research/Grading Algorithm Simulation.md).

    `thresholds` opsional: kalau diisi (ThresholdConfig, biasanya hasil fetch
    dari Vapor, dicache di app.services.batch_state), batas min/max
    per faktor dari situ dipakai menggantikan konstanta modul rules.py.
    Kalau None, fallback ke konstanta lokal (perilaku sama seperti sebelum
    ThresholdConfig ada).
    Return (factor_scores: Dict[str, FactorScore], final_score, grade).
    """
    raw_values = {
        "size": diameter_cm,
        "color": orange_percentage,
        "weight": weight_grams,
    }

    # Kwargs (min_*/max_*) per faktor buat di-pass ke score_size/score_color/
    # score_weight -- kosong (pakai default konstanta rules.py) kalau
    # thresholds tidak diisi.
    bounds_kwargs = {"size": {}, "color": {}, "weight": {}}
    if thresholds is not None:
        bounds_kwargs = {
            "size": {"min_cm": thresholds.size_min_cm, "max_cm": thresholds.size_max_cm},
            "color": {"min_pct": thresholds.color_min_pct, "max_pct": thresholds.color_max_pct},
            "weight": {"min_g": thresholds.weight_min_g, "max_g": thresholds.weight_max_g},
        }

    factor_scores = {}
    final_score = 0.0

    for factor, raw_value in raw_values.items():
        weight = WEIGHTS[factor]
        score = _SCORE_FUNCTIONS[factor](raw_value, **bounds_kwargs[factor])
        weighted_score = score * weight

        factor_scores[factor] = FactorScore(
            raw_value=raw_value,
            score=score,
            weight=weight,
            weighted_score=weighted_score,
        )
        final_score += weighted_score

    grade = rules.score_to_grade(final_score)

    min_factor_score = min(fs.score for fs in factor_scores.values())
    weakest_link_cap = rules.cap_grade_from_weakest_factor(min_factor_score)
    grade = max(grade, weakest_link_cap)

    return factor_scores, final_score, grade


def calculate_grade(
    device_id: str,
    batch_id: Optional[int],
    timestamp: str,
    diameter_cm: float,
    orange_percentage: float,
    weight_grams: float,
    image_paths: Optional[List[str]] = None,
    thresholds: Optional[ThresholdConfig] = None,
    shape_normal: Optional[bool] = None,
) -> GradingResult:
    """
    Hitung grade akhir dari tiga nilai mentah hasil vision + input berat,
    dibungkus jadi GradingResult (dipakai alur produksi lewat
    services/grading_service.py, butuh device_id/timestamp/dst).

    Alur:
    1. Tiap faktor dinormalisasi ke skor 0.0-1.0 lewat fungsi di rules.py
       (atau `thresholds` kalau diisi -- lihat _score_and_grade())
    2. Skor dikali bobotnya masing-masing (weights.py) -> weighted_score
    3. Semua weighted_score dijumlah -> final_score (0.0-1.0)
    4. final_score dipetakan ke grade 1-5 lewat rules.score_to_grade()

    `batch_id` sekarang int (FK ke tabel `batch` di Vapor, ERD_OranGo) --
    bukan string bebas seperti sebelumnya.
    `shape_normal` -- hasil cek bentuk (lihat app.vision.segmentation.
    calculate_solidity() di grading_service.py), dipetakan ke `bentuk_wajar`
    saat dikirim ke Vapor (vapor_client.send_grading_result).
    """
    factor_scores, final_score, grade = _score_and_grade(
        diameter_cm, orange_percentage, weight_grams, thresholds=thresholds
    )

    return GradingResult(
        device_id=device_id,
        batch_id=batch_id,
        timestamp=timestamp,
        diameter_cm=diameter_cm,
        orange_percentage=orange_percentage,
        weight_grams=weight_grams,
        factor_scores=factor_scores,
        final_score=final_score,
        grade=grade,
        image_paths=image_paths or [],
        shape_normal=shape_normal,
    )


def grade_fruit(
    diameter_cm: float,
    orange_percentage: float,
    weight_grams: float,
    thresholds: Optional[ThresholdConfig] = None,
) -> dict:
    """
    Versi ringkas untuk testing manual/script (misal scripts/test_grader.py)
    -- cukup 3 angka mentah, tanpa perlu device_id/timestamp/batch_id kayak
    calculate_grade(). Pakai logic yang sama persis (_score_and_grade()).

    Return dict: {"score": final_score, "grade": grade, "factors": {...}}
    """
    factor_scores, final_score, grade = _score_and_grade(
        diameter_cm, orange_percentage, weight_grams, thresholds=thresholds
    )
    return {
        "score": round(final_score, 4),
        "grade": grade,
        "factors": {name: round(fs.score, 4) for name, fs in factor_scores.items()},
    }
