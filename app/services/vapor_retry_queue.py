"""
Antrian in-memory (FIFO) buat payload hasil_sortir yang gagal terkirim ke
Vapor -- diisi oleh grading_service.process_grading() saat send_grading_result
gagal (lihat app/integrations/vapor_client.py), di-flush ulang oleh
run_retry_worker() lewat app/main.py lifespan.

SENGAJA in-memory murni, TIDAK disimpan ke disk (keputusan eksplisit user,
lihat docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md, Non-goals)
-- kalau proses Python restart/crash saat masih ada item pending, item itu
hilang. Ini batasan yang disadari & diterima untuk sekarang.
"""

import asyncio
from collections import deque

from app.integrations.vapor_client import send_hasil_sortir_payload
from app.utils.logger import get_logger

logger = get_logger(__name__)

_queue = deque()


def enqueue(payload: dict) -> None:
    """Dipanggil grading_service.process_grading() saat send_grading_result gagal."""
    _queue.append(payload)
    logger.info("Payload dimasukkan ke retry queue (ukuran queue sekarang=%d)", len(_queue))


def queue_size() -> int:
    return len(_queue)


async def flush_once() -> None:
    """
    Coba kirim ulang item paling lama di antrian (FIFO) satu per satu.
    Begitu SATU item gagal, langsung berhenti untuk siklus ini (bukan skip
    ke item berikutnya) -- asumsi: kalau satu gagal, kemungkinan besar
    semua gagal karena Vapor/network down, tidak perlu buang waktu coba
    semua (spec Task B poin 2). Sisa antrian dicoba lagi di siklus
    berikutnya lewat run_retry_worker().
    """
    while _queue:
        payload = _queue[0]
        sent = await send_hasil_sortir_payload(payload)
        if not sent:
            logger.warning(
                "Retry kirim ke Vapor masih gagal, berhenti untuk siklus ini "
                "(sisa di queue=%d)", len(_queue),
            )
            return
        _queue.popleft()
        logger.info("Retry kirim ke Vapor berhasil (sisa di queue=%d)", len(_queue))


async def run_retry_worker(interval_seconds: int) -> None:
    """
    Loop tak terbatas: flush_once() tiap interval_seconds detik, selama
    aplikasi hidup. Dibungkus try/except per-siklus supaya satu exception
    tak terduga tidak menjatuhkan seluruh task (spec: Error handling).
    Dijalankan sebagai asyncio.create_task() dari app/main.py lifespan,
    dibatalkan (task.cancel()) saat shutdown.
    """
    while True:
        try:
            await flush_once()
        except Exception:
            logger.exception("Retry worker gagal di satu siklus, lanjut ke siklus berikutnya")
        await asyncio.sleep(interval_seconds)
