"""
Endpoint yang DIMAKSUDKAN dipanggil VAPOR (bukan ESP32) saat operator klik
Start/Stop di UI iPad -- push batch_id + threshold aktif ke backend Python,
supaya grading_service.process_grading() bisa langsung pakai dari cache
in-memory (app/services/batch_state.py) tanpa fetch ke Vapor tiap grading
per buah.

STATUS (diperbarui 2026-08-19, lihat
docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md): endpoint ini
SAAT INI TIDAK PERNAH DIPANGGIL VAPOR. Vapor di-deploy ke Railway (cloud
publik), Python berjalan lokal di jaringan hotspot -- Vapor tidak bisa
membuka koneksi masuk ke Python, jadi push ini secara jaringan tidak
mungkin berhasil di setup sekarang. Jalur aktif yang benar-benar mengisi
app/services/batch_state.py sekarang adalah POLLING background
(app/services/batch_poller.py, dijadwalkan dari app/main.py lifespan) --
Python yang berkala nanya ke Vapor, bukan Vapor yang push ke Python.

Endpoint di bawah ini SENGAJA DIPERTAHANKAN (bukan dead code yang lupa
dihapus) buat jaga-jaga kalau topologi jaringan berubah nanti (misal Python
bisa dijangkau lewat tunnel) -- kalau itu terjadi, push lewat endpoint ini
akan langsung update cache yang sama tanpa nunggu siklus polling
berikutnya, tanpa perlu ubah kode apa pun di sini.

Alur yang DIMAKSUDKAN (belum berjalan): iPad klik Start -> Vapor bikin/
aktifkan row `batch` -> Vapor POST ke sini (/batch/activate) dengan
batch_id + threshold aktif (dari `aturan_threshold`) -> Python cache di
memory -> semua grading berikutnya pakai batch_id & threshold ini sampai
ada /batch/activate baru atau /batch/stop.

TODO: path ini ("/batch/activate", "/batch/stop") dan bentuk payload masih
ASUMSI dari sisi Python -- Vapor harus dikonfigurasi manggil endpoint ini
persis dengan kontrak di bawah kalau/waktu push ini benar-benar dipakai.
Sesuaikan kalau desain Vapor beda. Lihat
03-Decisions/Integrasi ERD Vapor - Threshold, Batch, Bentuk Wajar.md.
"""

from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app.models.threshold_config import ThresholdConfig
from app.services import batch_state
from app.utils.logger import get_logger

router = APIRouter(tags=["batch"])
logger = get_logger(__name__)


class CamelModel(BaseModel):
    """
    Vapor kirim JSON camelCase (dikonfirmasi lewat GET /api/grades,
    /api/aturan-threshold, dan POST /api/hasil-sortir tanggal 2026-08-18) --
    field Python di sini tetap snake_case, alias_generator yang urus
    konversinya otomatis. populate_by_name=True supaya tetap bisa dibikin
    manual pakai nama snake_case (misal di test) kalau perlu.
    """

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ThresholdPayload(CamelModel):
    """Mengikuti nama kolom tabel `aturan_threshold` persis (ERD_OranGo.svg)."""

    diameter_min: float
    diameter_maks: float
    berat_min: float
    berat_maks: float
    warna_oranye: float


class ActivateBatchRequest(CamelModel):
    batch_id: int
    threshold: ThresholdPayload


class StopBatchRequest(CamelModel):
    batch_id: Optional[int] = None  # opsional, cuma buat logging/sanity check


@router.post("/batch/activate")
def activate_batch(payload: ActivateBatchRequest):
    """
    Dipanggil Vapor begitu batch baru aktif (iPad klik Start). Cache
    batch_id + threshold di memory -- dipakai semua grading berikutnya
    sampai batch ini di-stop atau ada activate baru.
    """
    threshold = ThresholdConfig.from_vapor_response(payload.threshold.model_dump(by_alias=True))
    batch_state.activate_batch(payload.batch_id, threshold)

    logger.info(
        "Batch %s diaktifkan: diameter=%.2f-%.2fcm berat=%.1f-%.1fg warna>=%.1f%%",
        payload.batch_id, threshold.size_min_cm, threshold.size_max_cm,
        threshold.weight_min_g, threshold.weight_max_g, threshold.color_min_pct,
    )
    return {"status": "success", "active_batch_id": payload.batch_id}


@router.post("/batch/stop")
def stop_batch(payload: StopBatchRequest):
    """
    Dipanggil Vapor begitu batch di-stop (iPad klik Stop). Reset cache ke
    "tidak ada batch aktif" -- grading berikutnya (kalau masih ada, misal
    telat berhenti secara fisik) pakai batch_id=None + threshold default
    lokal, bukan nyangkut ke batch yang baru ditutup.
    """
    current = batch_state.get_active_batch_id()
    if payload.batch_id is not None and current is not None and payload.batch_id != current:
        logger.warning(
            "POST /batch/stop dengan batch_id=%s, tapi yang aktif sekarang batch_id=%s",
            payload.batch_id, current,
        )

    batch_state.deactivate_batch()
    logger.info("Batch %s dihentikan, cache direset ke default.", payload.batch_id or current)
    return {"status": "success"}


@router.get("/batch/active")
def get_active_batch():
    """Opsional -- buat debugging/verifikasi cache tanpa perlu buka log."""
    threshold = batch_state.get_active_threshold()
    return {
        "active_batch_id": batch_state.get_active_batch_id(),
        "threshold": {
            "diameter_min": threshold.size_min_cm,
            "diameter_maks": threshold.size_max_cm,
            "berat_min": threshold.weight_min_g,
            "berat_maks": threshold.weight_max_g,
            "warna_oranye": threshold.color_min_pct,
        },
    }
