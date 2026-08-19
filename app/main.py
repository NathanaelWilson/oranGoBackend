"""
Entry point FastAPI.

Jalankan dengan:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

Lifespan: start dua background task saat startup (batch/threshold poller &
retry worker buat kirim ulang hasil grading yang gagal ke Vapor), batalkan
keduanya saat shutdown. Lihat app/services/batch_poller.py &
app/services/vapor_retry_queue.py, dan
docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md untuk
penjelasan kenapa polling (bukan push) yang dipakai.
"""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import health, grade, batch
from app.config import settings
from app.services.batch_poller import run_poller
from app.services.vapor_retry_queue import run_retry_worker
from app.utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    poller_task = asyncio.create_task(run_poller(settings.BATCH_POLL_INTERVAL_SECONDS))
    retry_task = asyncio.create_task(run_retry_worker(settings.VAPOR_RETRY_INTERVAL_SECONDS))
    logger.info(
        "Background task dimulai: batch poller tiap %ds, retry worker tiap %ds",
        settings.BATCH_POLL_INTERVAL_SECONDS, settings.VAPOR_RETRY_INTERVAL_SECONDS,
    )
    try:
        yield
    finally:
        poller_task.cancel()
        retry_task.cancel()
        for task in (poller_task, retry_task):
            try:
                await task
            except asyncio.CancelledError:
                pass
        logger.info("Background task dihentikan.")


app = FastAPI(
    title="Jeruk Grading Backend",
    description="Backend Python untuk sistem grading jeruk otomatis berbasis IoT",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(grade.router)
app.include_router(batch.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=True)
