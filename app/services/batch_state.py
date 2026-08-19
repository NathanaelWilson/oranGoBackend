"""
Cache in-memory: batch_id & threshold grading yang lagi AKTIF.

Kenapa cache, bukan fetch ke Vapor tiap grading: operator klik "Start" di
iPad SEKALI per sesi sortir, bukan sekali per buah -- fetch ulang ke Vapor
tiap buah cuma nambah HTTP round-trip per buah tanpa manfaat (data batch/
threshold-nya gak berubah selama batch masih berjalan).

CATATAN ARSITEKTUR (diperbarui 2026-08-19, lihat
docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md): cache ini
SEKARANG diisi lewat POLLING background (app/services/batch_poller.py,
dijadwalkan dari app/main.py lifespan), BUKAN push dari Vapor. Vapor
di-deploy ke Railway (cloud publik), Python berjalan lokal di jaringan
hotspot -- Vapor tidak bisa membuka koneksi masuk ke Python, jadi push
secara jaringan tidak mungkin berhasil di setup sekarang.

Endpoint push POST /batch/activate & /batch/stop (app/api/routes/batch.py)
MASIH ADA dan MASIH memanggil activate_batch()/deactivate_batch() di bawah
ini kalau benar-benar dipanggil -- sengaja dipertahankan (bukan lupa
dihapus) buat jaga-jaga kalau topologi jaringan berubah nanti (misal lewat
tunnel), supaya push bisa langsung update cache tanpa nunggu polling
berikutnya. Tapi endpoint itu TIDAK PERNAH dipanggil Vapor saat ini --
satu-satunya jalur aktif yang benar-benar mengisi cache ini adalah
batch_poller.py.

State ini module-level (in-memory, per-process) -- cukup untuk deployment
single-instance seperti sekarang. Kalau nanti backend di-scale ke banyak
proses/instance, ini perlu dipindah ke shared store (Redis dst).
"""

from typing import Optional

from app.models.threshold_config import ThresholdConfig

_active_batch_id: Optional[int] = None
_active_threshold: ThresholdConfig = ThresholdConfig.default()


def activate_batch(batch_id: int, threshold: ThresholdConfig) -> None:
    """
    Dipanggil dari app.services.batch_poller (jalur aktif sekarang, tiap
    siklus polling) begitu batch aktif ditemukan di Vapor. Juga dipanggil
    dari handler POST /batch/activate (app/api/routes/batch.py) kalau
    endpoint push itu benar-benar di-hit -- lihat catatan modul di atas.
    """
    global _active_batch_id, _active_threshold
    _active_batch_id = batch_id
    _active_threshold = threshold


def deactivate_batch() -> None:
    """
    Dipanggil dari app.services.batch_poller (jalur aktif, tiap siklus kalau
    tidak ada batch aktif di Vapor) atau handler POST /batch/stop (kalau
    endpoint push itu di-hit -- lihat catatan modul di atas). Reset ke
    keadaan "tidak ada batch aktif" -- batch_id balik ke None, threshold
    balik ke default lokal (bukan nyangkut ke threshold batch yang baru
    saja ditutup).
    """
    global _active_batch_id, _active_threshold
    _active_batch_id = None
    _active_threshold = ThresholdConfig.default()


def get_active_batch_id() -> Optional[int]:
    return _active_batch_id


def get_active_threshold() -> ThresholdConfig:
    return _active_threshold
