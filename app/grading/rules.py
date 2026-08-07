"""
Aturan/threshold yang memetakan weighted score (0-1) ke salah satu
dari 5 grade.

Dipisah dari grader.py supaya batas tiap grade gampang di-tuning tanpa
ubah logic scoring.
"""

# TODO: sesuaikan batas skor tiap grade berdasarkan hasil eksperimen
GRADE_THRESHOLDS = [
    (0.85, 1),  # skor >= 0.85 -> grade 1 (terbaik)
    (0.70, 2),
    (0.55, 3),
    (0.40, 4),
    (0.00, 5),  # sisanya -> grade 5 (terendah)
]


def score_to_grade(score: float) -> int:
    for min_score, grade in GRADE_THRESHOLDS:
        if score >= min_score:
            return grade
    return GRADE_THRESHOLDS[-1][1]
