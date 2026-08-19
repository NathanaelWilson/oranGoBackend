"""
ThresholdConfig -- batas min/max per faktor (size/color/weight) yang dipakai
grader.py buat normalisasi skor, alternatif dari konstanta hardcoded di
app/grading/rules.py.

Sumbernya bisa dua:
1. Default lokal (DEFAULT_THRESHOLD_CONFIG) -- konstanta dari rules.py,
   dipakai kalau Vapor tidak bisa dihubungi atau belum ada threshold aktif.
2. Aktif dari Vapor (ThresholdConfig.from_vapor_response()) -- hasil fetch
   Vapor lewat POST /batch/activate (app/api/routes/batch.py), di-cache di
   app.services.batch_state -- berdasarkan tabel
   `aturan_threshold` (ERD_OranGo, lihat 03-Decisions/Integrasi ERD Vapor -
   Threshold, Batch, Bentuk Wajar.md di Obsidian vault).

CATATAN PENTING: skema `aturan_threshold` di Vapor cuma punya SATU kolom
`warnaOranye` (bukan pasangan min/max seperti diameterMin/diameterMaks
atau beratMin/beratMaks). Diasumsikan itu representasi COLOR_MIN_PCT
(ambang bawah warna matang) -- color_max_pct TETAP dari konstanta lokal
rules.COLOR_MAX_PCT, karena tidak ada kolom itu di skema Vapor. Ini ASUMSI,
belum dikonfirmasi ke skema Vapor asli -- sesuaikan kalau ternyata beda.
"""

from dataclasses import dataclass

from app.grading import rules


@dataclass
class ThresholdConfig:
    size_min_cm: float
    size_max_cm: float
    weight_min_g: float
    weight_max_g: float
    color_min_pct: float
    color_max_pct: float

    @classmethod
    def default(cls) -> "ThresholdConfig":
        """Fallback ke konstanta lokal app/grading/rules.py."""
        return cls(
            size_min_cm=rules.SIZE_MIN_CM,
            size_max_cm=rules.SIZE_MAX_CM,
            weight_min_g=rules.WEIGHT_MIN_G,
            weight_max_g=rules.WEIGHT_MAX_G,
            color_min_pct=rules.COLOR_MIN_PCT,
            color_max_pct=rules.COLOR_MAX_PCT,
        )

    @classmethod
    def from_vapor_response(cls, data: dict) -> "ThresholdConfig":
        """
        Parse response GET /api/aturan-threshold dari Vapor.

        Field camelCase (dikonfirmasi lewat curl langsung ke Vapor production
        tanggal 2026-08-18): diameterMin, diameterMaks, beratMin, beratMaks,
        warnaOranye. color_max_pct TIDAK ada di skema Vapor -- tetap pakai
        rules.COLOR_MAX_PCT (lihat catatan modul di atas).
        """
        return cls(
            size_min_cm=float(data["diameterMin"]),
            size_max_cm=float(data["diameterMaks"]),
            weight_min_g=float(data["beratMin"]),
            weight_max_g=float(data["beratMaks"]),
            color_min_pct=float(data["warnaOranye"]),
            color_max_pct=rules.COLOR_MAX_PCT,
        )


DEFAULT_THRESHOLD_CONFIG = ThresholdConfig.default()
