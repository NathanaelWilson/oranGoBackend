"""
Cache in-memory: batch_id & threshold grading yang lagi AKTIF.

Kenapa cache, bukan fetch ke Vapor tiap grading: operator klik "Start" di
iPad SEKALI per sesi sortir, bukan sekali per buah -- fetch ulang ke Vapor
tiap buah cuma nambah 2 HTTP round-trip per buah tanpa manfaat (data batch/
threshold-nya gak berubah selama batch masih berjalan). Vapor yang PUSH data
ke sini lewat POST /batch/activate saat iPad klik start (lihat
app/api/routes/batch.py), bukan Python yang polling/fetch.

State ini module-level (in-memory, per-process) -- cukup untuk deployment
single-instance seperti sekarang. Kalau nanti backend di-scale ke banyak
proses/instance, ini perlu dipindah ke shared store (Redis dst).
"""

from typing import Optional

from app.models.threshold_config import ThresholdConfig

_active_batch_id: Optional[int] = None
_active_threshold: ThresholdConfig = ThresholdConfig.default()


def activate_batch(batch_id: int, threshold: ThresholdConfig) -> None:
    """Dipanggil dari handler POST /batch/activate saat Vapor kasih tahu batch baru aktif."""
    global _active_batch_id, _active_threshold
    _active_batch_id = batch_id
    _active_threshold = threshold


def deactivate_batch() -> None:
    """
    Dipanggil dari handler POST /batch/stop. Reset ke keadaan "tidak ada
    batch aktif" -- batch_id balik ke None, threshold balik ke default
    lokal (bukan nyangkut ke threshold batch yang baru saja ditutup).
    """
    global _active_batch_id, _active_threshold
    _active_batch_id = None
    _active_threshold = ThresholdConfig.default()


def get_active_batch_id() -> Optional[int]:
    return _active_batch_id


def get_active_threshold() -> ThresholdConfig:
    return _active_threshold
