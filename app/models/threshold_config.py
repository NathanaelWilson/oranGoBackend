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
`warna_oranye` (bukan pasangan min/max seperti diameter_min/diameter_maks
atau berat_min/berat_maks). Diasumsikan itu representasi COLOR_MIN_PCT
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
        Parse response GET aturan_threshold aktif dari Vapor.

        Field yang diharapkan (nama kolom `aturan_threshold` di ERD, lihat
        ERD_OranGo.svg): diameter_min, diameter_maks, berat_min, berat_maks,
        warna_oranye. color_max_pct TIDAK ada di skema Vapor -- tetap pakai
        rules.COLOR_MAX_PCT (lihat catatan modul di atas).

        TODO: sesuaikan nama field di bawah kalau kontrak JSON aktual Vapor
        beda dari nama kolom DB (misal di-camelCase-kan atau dibungkus di
        dalam key lain).
        """
        return cls(
            size_min_cm=float(data["diameter_min"]),
            size_max_cm=float(data["diameter_maks"]),
            weight_min_g=float(data["berat_min"]),
            weight_max_g=float(data["berat_maks"]),
            color_min_pct=float(data["warna_oranye"]),
            color_max_pct=rules.COLOR_MAX_PCT,
        )


DEFAULT_THRESHOLD_CONFIG = ThresholdConfig.default()
