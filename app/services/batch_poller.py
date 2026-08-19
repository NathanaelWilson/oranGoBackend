"""
Background poller: refresh app.services.batch_state (cache batch_id +
threshold aktif) dari Vapor tiap beberapa detik, tanpa perlu Vapor push ke
Python (Vapor di cloud publik tidak bisa reach Python di jaringan hotspot
lokal -- lihat docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md).

"Batch aktif" didefinisikan sebagai baris GET /api/batches dengan
selesaiPada == None (dikonfirmasi saat implementasi terhadap data asli
Vapor). Kalau ada lebih dari satu, dipilih yang mulaiPada paling baru.
Threshold-nya diambil lewat retailGrade.id yang match antara baris batch &
baris GET /api/aturan-threshold.

Kegagalan fetch (network/HTTP) TIDAK mereset cache ke default -- cache
dibiarkan seperti kondisi terakhir, cukup log warning (beda dengan "memang
tidak ada batch aktif", yang justru harus mereset cache).
"""

import asyncio
from typing import Optional

from app.integrations.vapor_client import fetch_batches, fetch_threshold_for_grade
from app.models.threshold_config import ThresholdConfig
from app.services import batch_state
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _find_active_batch(batches: list) -> Optional[dict]:
    """Batch dengan selesaiPada == None; kalau lebih dari satu, ambil mulaiPada paling baru."""
    active = [b for b in batches if b.get("selesaiPada") is None]
    if not active:
        return None
    return max(active, key=lambda b: b.get("mulaiPada") or "")


async def poll_once() -> None:
    """Satu siklus polling: fetch batches -> cari yang aktif -> update/reset cache."""
    batches = await fetch_batches()
    if batches is None:
        logger.warning("Gagal fetch /batches dari Vapor, cache batch dibiarkan seperti sebelumnya")
        return

    active_batch = _find_active_batch(batches)
    previous_batch_id = batch_state.get_active_batch_id()

    if active_batch is None:
        if previous_batch_id is not None:
            logger.info(
                "Tidak ada batch aktif di Vapor, reset cache (sebelumnya batch=%s)",
                previous_batch_id,
            )
        batch_state.deactivate_batch()
        return

    batch_id = active_batch["id"]
    retail_grade_id = (active_batch.get("retailGrade") or {}).get("id")
    if retail_grade_id is None:
        logger.warning("Batch aktif id=%s tidak punya retailGrade, lewati update cache", batch_id)
        return

    threshold_data = await fetch_threshold_for_grade(retail_grade_id)
    if threshold_data is None:
        logger.warning(
            "Gagal ambil threshold untuk retailGrade=%s (batch=%s), cache "
            "dibiarkan seperti sebelumnya",
            retail_grade_id, batch_id,
        )
        return

    threshold = ThresholdConfig.from_vapor_response(threshold_data)
    batch_state.activate_batch(batch_id, threshold)
    if previous_batch_id != batch_id:
        logger.info("Batch %s diaktifkan lewat polling (retailGrade=%s)", batch_id, retail_grade_id)


async def run_poller(interval_seconds: int) -> None:
    """
    Loop tak terbatas: poll_once() tiap interval_seconds detik, selama
    aplikasi hidup. Dibungkus try/except per-siklus supaya satu exception
    tak terduga tidak menjatuhkan seluruh task (spec: Error handling).
    Dijalankan sebagai asyncio.create_task() dari app/main.py lifespan,
    dibatalkan (task.cancel()) saat shutdown.
    """
    while True:
        try:
            await poll_once()
        except Exception:
            logger.exception("Poller gagal di satu siklus, lanjut ke siklus berikutnya")
        await asyncio.sleep(interval_seconds)
