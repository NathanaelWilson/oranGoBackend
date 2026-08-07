"""
Logic utama weighted scoring: gabungkan diameter, %warna orange, dan
berat jadi satu skor (0-1), lalu dipetakan ke grade lewat rules.py.
"""

from app.grading.weights import WEIGHTS
from app.grading.rules import score_to_grade


def calculate_score(diameter_cm: float, orange_percentage: float, weight_grams: float) -> float:
    """
    TODO:
    - normalisasi tiap metrik ke skala 0-1 (butuh nilai min/max acuan
      per metrik, misal diameter ideal 6-8cm, %warna ideal >80%, dst)
    - kombinasikan pakai WEIGHTS jadi satu skor akhir
    """
    raise NotImplementedError


def grade_fruit(diameter_cm: float, orange_percentage: float, weight_grams: float) -> dict:
    score = calculate_score(diameter_cm, orange_percentage, weight_grams)
    grade = score_to_grade(score)
    return {"score": score, "grade": grade}
