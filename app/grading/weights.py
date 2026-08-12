"""
Bobot untuk perhitungan weighted score grading.

Pisahkan dari grader.py supaya gampang di-tuning tanpa sentuh logic
perhitungan. Total bobot idealnya = 1.0.
"""

# TODO: sesuaikan nilai berdasarkan eksperimen/domain knowledge
WEIGHTS = {
    "size": 0.25,
    "color": 0.5,
    "weight": 0.25,
}
