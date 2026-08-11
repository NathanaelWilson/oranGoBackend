"""
Logic utama weighted scoring: gabungkan diameter, %warna orange, dan
berat jadi satu skor (0-1), lalu dipetakan ke grade lewat rules.py.

Tiap metrik dinormalisasi dulu ke skala 0-1 (min-max scaling, dipotong/
clamp di kedua ujung) sebelum dikombinasikan pakai bobot dari weights.py.
Ini supaya metrik dengan satuan & rentang beda jauh (cm vs % vs gram)
bisa digabung secara adil -- tanpa normalisasi, gram akan mendominasi
skor cuma karena angkanya jauh lebih besar dari 0-1 atau 0-100.

DIAMETER_MIN/MAX_CM dan WEIGHT_MIN/MAX_G di bawah ini ASUMSI AWAL,
representasi kasar rentang ukuran jeruk pada umumnya. Ganti dengan
rentang asli dari varietas jeruk yang kamu grading (idealnya dari hasil
pengukuran sampel asli, bukan tebakan).
"""

from app.grading.weights import WEIGHTS
from app.grading.rules import score_to_grade

# TODO: sesuaikan dengan varietas jeruk & standar grading kamu yang sebenarnya
DIAMETER_MIN_CM = 5.0
DIAMETER_MAX_CM = 8.5

WEIGHT_MIN_G = 80.0
WEIGHT_MAX_G = 250.0


def _normalize(value: float, min_value: float, max_value: float) -> float:
    """
    Skala linear `value` dari rentang [min_value, max_value] ke [0, 1],
    lalu clamp supaya nilai di luar rentang yang diharapkan tetap
    menghasilkan skor valid (0 atau 1), bukan negatif/>1.
    """
    if max_value <= min_value:
        raise ValueError("max_value harus lebih besar dari min_value")
    normalized = (value - min_value) / (max_value - min_value)
    return max(0.0, min(1.0, normalized))


def calculate_score(diameter_cm: float, orange_percentage: float, weight_grams: float) -> float:
    size_score = _normalize(diameter_cm, DIAMETER_MIN_CM, DIAMETER_MAX_CM)
    color_score = _normalize(orange_percentage, 0.0, 100.0)
    weight_score = _normalize(weight_grams, WEIGHT_MIN_G, WEIGHT_MAX_G)

    return (
        size_score * WEIGHTS["size"]
        + color_score * WEIGHTS["color"]
        + weight_score * WEIGHTS["weight"]
    )


def grade_fruit(diameter_cm: float, orange_percentage: float, weight_grams: float) -> dict:
    """
    Entry point utama modul grading. Kembalikan dict berisi score mentah
    dan grade akhir (A/B/C/Edible/Reject), plus echo input-nya untuk
    kemudahan logging/debug di pemanggil.
    """
    score = calculate_score(diameter_cm, orange_percentage, weight_grams)
    grade = score_to_grade(score)
    return {
        "score": round(score, 4),
        "grade": grade,
        "diameter_cm": round(diameter_cm, 2),
        "orange_percentage": round(orange_percentage, 2),
        "weight_grams": round(weight_grams, 2),
    }