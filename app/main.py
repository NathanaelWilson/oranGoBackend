"""
Entry point FastAPI.

Jalankan dengan:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""

from fastapi import FastAPI

from app.api.routes import health, grade, batch
from app.config import settings

app = FastAPI(
    title="Jeruk Grading Backend",
    description="Backend Python untuk sistem grading jeruk otomatis berbasis IoT",
    version="0.1.0",
)

app.include_router(health.router)
app.include_router(grade.router)
app.include_router(batch.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=True)
