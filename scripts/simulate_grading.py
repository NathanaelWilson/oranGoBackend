"""
Simulasi algoritma grading saat ini (app.grading.grader) di banyak kombinasi
input sintetis, untuk mengevaluasi perilaku weighted-scoring sebelum
menambahkan rules tambahan.

Cara pakai (dari root folder project):
    python scripts/simulate_grading.py

Output: dua CSV di data/ (grading_simulation_full.csv,
grading_simulation_scenarios.csv) -- lihat juga catatan hasil di Obsidian
vault: 04-Research/Grading Algorithm Simulation.md
"""

import sys
import itertools
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.grading.grader import grade_fruit

# ---------------------------------------------------------------------
# 1. FACTORIAL SWEEP -- kombinasi luas untuk lihat pola umum
# ---------------------------------------------------------------------
diameter_levels = [3.0, 4.5, 5.5, 6.5, 7.5, 8.5]       # cm (bawah min .. atas max)
weight_levels = [40, 60, 90, 120, 150, 180, 210]        # gram
color_levels = [5, 20, 30, 45, 60, 75, 90, 95, 100]     # % oranye matang

rows = []
for d, w, c in itertools.product(diameter_levels, weight_levels, color_levels):
    result = grade_fruit(d, c, w)
    rows.append({
        "diameter_cm": d,
        "weight_grams": w,
        "orange_pct": c,
        "score_size": result["factors"]["size"],
        "score_color": result["factors"]["color"],
        "score_weight": result["factors"]["weight"],
        "final_score": result["score"],
        "grade": result["grade"],
    })

df = pd.DataFrame(rows)

# Flag: faktor paling buruk sangat rendah (<=0.15 ~ mendekati floor) tapi
# grade akhir masih "bagus" (1 atau 2) -- ini gejala compensation flaw.
df["min_factor_score"] = df[["score_size", "score_color", "score_weight"]].min(axis=1)
df["worst_factor"] = df[["score_size", "score_color", "score_weight"]].idxmin(axis=1).str.replace("score_", "")
df["compensation_flag"] = (df["min_factor_score"] <= 0.15) & (df["grade"] <= 2)

# ---------------------------------------------------------------------
# 2. NAMED SCENARIOS -- kasus representatif buat didiskusikan
# ---------------------------------------------------------------------
scenarios = [
    ("Ideal (semua prima)", 7.0, 90, 150),
    ("Kecil tapi matang penuh", 4.0, 92, 50),
    ("Besar+berat tapi SANGAT belum matang (hijau)", 7.5, 15, 160),
    ("Besar+berat tapi warna cukup buruk (borderline)", 7.5, 45, 160),
    ("Ukuran & berat pas-pasan tengah, warna mid", 6.0, 60, 120),
    ("Oversize + overweight (indikasi anomali/gemel)", 9.0, 90, 210),
    ("Diameter bagus, berat sangat ringan (indikasi kopong/kering)", 7.5, 80, 45),
    ("Diameter kecil, berat sangat berat (indikasi anomali ukur)", 4.2, 80, 190),
    ("Semua di titik minimum tepat", 4.5, 30, 60),
    ("Warna nyaris nol (kemungkinan mentah total / rusak)", 6.5, 2, 140),
]

scen_rows = []
for label, d, c, w in scenarios:
    result = grade_fruit(d, c, w)
    scen_rows.append({
        "scenario": label,
        "diameter_cm": d,
        "orange_pct": c,
        "weight_grams": w,
        "score_size": result["factors"]["size"],
        "score_color": result["factors"]["color"],
        "score_weight": result["factors"]["weight"],
        "final_score": result["score"],
        "grade": result["grade"],
    })
scen_df = pd.DataFrame(scen_rows)

# ---------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------
pd.set_option("display.width", 160)
pd.set_option("display.max_columns", None)

print("=== NAMED SCENARIOS (current algorithm) ===")
print(scen_df.to_string(index=False))

print("\n=== FACTORIAL SWEEP SUMMARY ===")
print(f"Total kombinasi: {len(df)}")
print(f"Kasus 'compensation flag' (1 faktor sangat buruk tapi grade <=2): {df['compensation_flag'].sum()}")

print("\n=== CONTOH COMPENSATION FLAG (top 15) ===")
flagged = df[df["compensation_flag"]].sort_values("min_factor_score").head(15)
print(flagged[["diameter_cm", "weight_grams", "orange_pct", "score_size", "score_color", "score_weight", "final_score", "grade", "worst_factor"]].to_string(index=False))

print("\n=== DISTRIBUSI GRADE (factorial sweep) ===")
print(df["grade"].value_counts().sort_index())

print("\n=== DISTRIBUSI GRADE per worst_factor (untuk grade 1-2 saja) ===")
top_grades = df[df["grade"] <= 2]
print(top_grades["worst_factor"].value_counts())

# Simpan
project_root = Path(__file__).resolve().parent.parent
data_dir = project_root / "data"
data_dir.mkdir(exist_ok=True)
out_path = data_dir / "grading_simulation_full.csv"
df.to_csv(out_path, index=False)
scen_path = data_dir / "grading_simulation_scenarios.csv"
scen_df.to_csv(scen_path, index=False)
print(f"\nSaved: {out_path}")
print(f"Saved: {scen_path}")
