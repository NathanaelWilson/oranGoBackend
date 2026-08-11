"""
Aturan/threshold yang memetakan weighted score (0-1) ke salah satu dari
5 grade: A, B, C, Edible, Reject (dari terbaik ke terburuk).

- A       : kualitas terbaik (ukuran besar, warna matang penuh, berat ideal)
- B       : kualitas bagus, sedikit di bawah A
- C       : standar, masih layak jual normal
- Edible  : di bawah standar jual reguler tapi masih layak konsumsi
            (misal buat pasar lokal/olahan, bukan display premium)
- Reject  : tidak masuk kategori manapun (terlalu kecil/rusak warnanya
            secara signifikan)

Dipisah dari grader.py supaya batas tiap grade gampang di-tuning tanpa
ubah logic scoring. Angka di bawah ini ASUMSI AWAL -- sesuaikan setelah
kamu punya data grading manual sebagai pembanding.
"""

GRADE_THRESHOLDS = [
    (0.85, "A"),
    (0.70, "B"),
    (0.55, "C"),
    (0.35, "Edible"),
    (0.00, "Reject"),
]


def score_to_grade(score: float) -> str:
    for min_score, grade in GRADE_THRESHOLDS:
        if score >= min_score:
            return grade
    return GRADE_THRESHOLDS[-1][1]