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


def score_size(diameter_cm: float, min_cm: float = SIZE_MIN_CM, max_cm: float = SIZE_MAX_CM) -> float:
    """
    Normalisasi diameter (cm) ke skor 0.0 - 1.0, interpolasi linear.

    min_cm/max_cm default ke konstanta modul (SIZE_MIN_CM/SIZE_MAX_CM), tapi
    bisa di-override per-panggilan -- dipakai grader.py kalau ada
    ThresholdConfig aktif dari Vapor (lihat app/models/threshold_config.py).
    """
    if diameter_cm <= min_cm:
        return 0.0
    if diameter_cm >= max_cm:
        return 1.0
    return (diameter_cm - min_cm) / (max_cm - min_cm)


# =====================================================================
# COLOR — persentase pixel oranye pada area buah (%)
# =====================================================================
COLOR_MIN_PCT = 30.0   # <= ini dianggap skor 0.0 (masih hijau/belum matang)
COLOR_MAX_PCT = 95.0   # >= ini dianggap skor 1.0 (matang penuh)


def score_color(orange_percentage: float, min_pct: float = COLOR_MIN_PCT, max_pct: float = COLOR_MAX_PCT) -> float:
    """
    Normalisasi %warna oranye ke skor 0.0 - 1.0, interpolasi linear.

    min_pct/max_pct default ke konstanta modul, bisa di-override sama seperti
    score_size() -- lihat catatan di situ. CATATAN: aturan_threshold di Vapor
    cuma nyimpen SATU nilai warna_oranye (bukan pasangan min/max) -- lihat
    ThresholdConfig.from_vapor_response() soal bagaimana ini dipetakan.
    """
    if orange_percentage <= min_pct:
        return 0.0
    if orange_percentage >= max_pct:
        return 1.0
    return (orange_percentage - min_pct) / (max_pct - min_pct)


# =====================================================================
# WEIGHT — berat hasil timbangan load cell (gram)
# =====================================================================
WEIGHT_MIN_G = 50.0    # <= ini dianggap skor 0.0
WEIGHT_MAX_G = 150.0   # >= ini dianggap skor 1.0

def score_weight(weight_grams: float, min_g: float = WEIGHT_MIN_G, max_g: float = WEIGHT_MAX_G) -> float:
    """
    Normalisasi berat (gram) ke skor 0.0 - 1.0, interpolasi linear.

    min_g/max_g default ke konstanta modul, bisa di-override sama seperti
    score_size().
    """
    if weight_grams <= min_g:
        return 0.0
    if weight_grams >= max_g:
        return 1.0
    return (weight_grams - min_g) / (max_g - min_g)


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
# Threshold dikalibrasi dari kasus konkret (bukan sekadar dugaan) terhadap
# WEIGHT_MIN_G/WEIGHT_MAX_G & SIZE_MIN_CM/SIZE_MAX_CM saat kalibrasi ini
# dibuat (2026-08-13). Kalau konstanta itu diubah lagi, angka cm/gram di
# bawah ini ikut bergeser -- FACTOR_FLOOR_SCORE/FACTOR_LOW_SCORE sendiri
# (skala 0.0-1.0) tidak perlu diubah:
# - FACTOR_FLOOR_SCORE (0.15) ~ diameter <=5.03cm / berat <=65g / warna <=39.75%
#   -> faktor praktis di titik floor, grade dipaksa ke 5 (reject).
# - FACTOR_LOW_SCORE (0.25) ~ diameter <=5.375cm / berat <=75g / warna <=46.25%
#   -> dikonfirmasi dari kasus nyata: diameter 5.3cm & berat 90g (saat itu
#   WEIGHT_MIN_G/MAX_G=60/180) harus sudah turun ke grade 4 walau faktor
#   lain sempurna.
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