"""
Entry point aplikasi FastAPI.

Menjalankan:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

Route yang di-register di sini hanya "pintu masuk" HTTP — logic sebenarnya
ada di app/services/grading_service.py.
"""

from fastapi import FastAPI

from app.api.routes import ingest, health

app = FastAPI(
    title="Jeruk Grading Backend",
    description="Backend penerima data IoT (foto + berat) untuk grading jeruk otomatis.",
    version="0.1.0",
)

app.include_router(health.router)
app.include_router(ingest.router)


@app.get("/")
def root():
    return {"service": "jeruk-grading-backend", "status": "running"}
