"""
Rules per-faktor untuk grading jeruk.

Setiap faktor (size, color, weight) punya fungsi sendiri yang mengubah nilai
mentah hasil vision/input jadi skor ternormalisasi 0.0 - 1.0. Skor ini nanti
dikalikan bobotnya (app/grading/weights.py) oleh grader.py untuk menghasilkan
final_score, yang kemudian dipetakan ke grade 1-5 lewat score_to_grade().

Sengaja dipisah dari grader.py supaya batas-batas ini gampang di-tuning
tanpa perlu sentuh logic penggabungan skornya. Nilai di bawah ini asumsi
awal (jeruk siam/mandarin ukuran umum) — sesuaikan dengan data lapangan.
"""

# =====================================================================
# SIZE — diameter hasil pengukuran vision (cm)
# =====================================================================
SIZE_MIN_CM = 4.5   # <= ini dianggap skor 0.0 (terlalu kecil)
SIZE_MAX_CM = 8.0   # >= ini dianggap skor 1.0 (ukuran maksimal/prima)


def score_size(diameter_cm: float) -> float:
    """Normalisasi diameter (cm) ke skor 0.0 - 1.0, interpolasi linear."""
    if diameter_cm <= SIZE_MIN_CM:
        return 0.0
    if diameter_cm >= SIZE_MAX_CM:
        return 1.0
    return (diameter_cm - SIZE_MIN_CM) / (SIZE_MAX_CM - SIZE_MIN_CM)


# =====================================================================
# COLOR — persentase pixel oranye pada area buah (%)
# =====================================================================
COLOR_MIN_PCT = 30.0   # <= ini dianggap skor 0.0 (masih hijau/belum matang)
COLOR_MAX_PCT = 95.0   # >= ini dianggap skor 1.0 (matang penuh)


def score_color(orange_percentage: float) -> float:
    """Normalisasi %warna oranye ke skor 0.0 - 1.0, interpolasi linear."""
    if orange_percentage <= COLOR_MIN_PCT:
        return 0.0
    if orange_percentage >= COLOR_MAX_PCT:
        return 1.0
    return (orange_percentage - COLOR_MIN_PCT) / (COLOR_MAX_PCT - COLOR_MIN_PCT)


# =====================================================================
# WEIGHT — berat hasil timbangan load cell (gram)
# =====================================================================
WEIGHT_MIN_G = 50.0    # <= ini dianggap skor 0.0
WEIGHT_MAX_G = 150.0   # >= ini dianggap skor 1.0

def score_weight(weight_grams: float) -> float:
    """Normalisasi berat (gram) ke skor 0.0 - 1.0, interpolasi linear."""
    if weight_grams <= WEIGHT_MIN_G:
        return 0.0
    if weight_grams >= WEIGHT_MAX_G:
        return 1.0
    return (weight_grams - WEIGHT_MIN_G) / (WEIGHT_MAX_G - WEIGHT_MIN_G)


# =====================================================================
# GRADE BOUNDARIES — final_score (weighted, 0.0 - 1.0) -> grade 1-5
# =====================================================================
# Urutan dari threshold tertinggi ke terendah. Grade 1 = kualitas terbaik.
# Diurutkan sebagai (batas_bawah_inklusif, grade).
# GRADE_BOUNDARIES = [
#     (0.90, 1),
#     (0.75, 2),
#     (0.65, 3),
#     (0.60, 4),
#     (0.00, 5),
# ]

GRADE_BOUNDARIES = [
    (0.90, 1),
    (0.75, 2),
    (0.65, 3),
    (0.60, 4),
    (0.00, 5),
]


def score_to_grade(final_score: float) -> int:
    """Konversi final_score ke grade 1-5 berdasarkan GRADE_BOUNDARIES."""
    for threshold, grade in GRADE_BOUNDARIES:
        if final_score >= threshold:
            return grade
    return GRADE_BOUNDARIES[-1][1]


# =====================================================================
# WEAKEST-LINK OVERRIDE -- cap grade berdasarkan faktor TERLEMAH saja
# =====================================================================
# Weighted average bisa "menyembunyikan" satu faktor yang sangat buruk kalau
# dua faktor lain bagus (misal diameter di titik minimum tapi berat & warna
# maksimal tetap bisa lolos grade 2). Override ini independen dari
# final_score -- lihat simulasi & reasoning lengkap di Obsidian vault:
# 04-Research/Grading Algorithm Simulation.md dan 03-Decisions/Weakest-Link
# Grading Override.md.
#
# Threshold dikalibrasi dari kasus konkret (bukan sekadar dugaan):
# - FACTOR_FLOOR_SCORE (0.15) ~ diameter <=5.03cm / berat <=78g / warna <=39.75%
#   -> faktor praktis di titik floor, grade dipaksa ke 5 (reject).
# - FACTOR_LOW_SCORE (0.25) ~ diameter <=5.375cm / berat <=90g / warna <=46.25%
#   -> dikonfirmasi dari kasus nyata: diameter 5.3cm & berat 90g harus sudah
#   turun ke grade 4 walau faktor lain sempurna.
FACTOR_FLOOR_SCORE = 0.15
FACTOR_LOW_SCORE = 0.25


def cap_grade_from_weakest_factor(min_factor_score: float) -> int:
    """
    Grade maksimal yang boleh dicapai berdasarkan skor faktor TERLEMAH
    (size/color/weight) sendirian, terlepas dari weighted average.

    Return 1 (tidak ada cap tambahan) kalau faktor terlemah masih di atas
    FACTOR_LOW_SCORE -- grade akhir sepenuhnya ditentukan final_score seperti
    biasa.
    """
    if min_factor_score <= FACTOR_FLOOR_SCORE:
        return 5
    if min_factor_score <= FACTOR_LOW_SCORE:
        return 4
    return 1