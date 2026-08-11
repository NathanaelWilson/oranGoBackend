"""
SEMENTARA -- pengganti data berat asli dari load cell, dipakai buat
testing algoritma grading sebelum hardware ESP32 + load cell benar-benar
terhubung dan mengirim data.

Begitu app/integrations menerima weight_grams asli dari request ESP32
(lihat app/api/schemas/request_schema.py), modul ini TIDAK DIPAKAI LAGI
di alur produksi -- cukup dipakai di script testing/development.

5 "kelas berat" di bawah ini merepresentasikan kira-kira sebaran ukuran
jeruk yang umum (extra small - extra large). Tiap panggilan pilih satu
kelas SECARA RANDOM, lalu kembalikan angka acak dalam rentang kelas itu
-- mensimulasikan variasi berat asli antar jeruk yang lewat sortir.
"""

import random

# (label, (berat_min_gram, berat_max_gram))
# TODO: sesuaikan rentang ini dengan jeruk asli yang mau kamu grading
DUMMY_WEIGHT_CLASSES = [
    ("extra_small", (80, 110)),
    ("small", (110, 140)),
    ("medium", (140, 170)),
    ("large", (170, 210)),
    ("extra_large", (210, 250)),
]


def get_dummy_weight() -> float:
    """Pilih salah satu dari 5 kelas berat secara random, kembalikan
    angka acak (gram) dalam rentang kelas tersebut."""
    _, (min_g, max_g) = random.choice(DUMMY_WEIGHT_CLASSES)
    return round(random.uniform(min_g, max_g), 1)


def get_dummy_weight_with_class() -> tuple[str, float]:
    """Sama seperti get_dummy_weight(), tapi juga kembalikan label
    kelasnya -- berguna buat debug/testing biar kelihatan kelas mana
    yang kepilih di tiap percobaan."""
    label, (min_g, max_g) = random.choice(DUMMY_WEIGHT_CLASSES)
    return label, round(random.uniform(min_g, max_g), 1)