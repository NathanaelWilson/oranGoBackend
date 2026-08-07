"""
Endpoint kesehatan service.

Berguna buat ESP32 (atau siapapun) cek apakah backend hidup dan siap
menerima data sebelum kirim payload foto+berat yang lebih besar.
"""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check():
    # TODO: tambahkan cek koneksi ke Vapor kalau perlu (misal ping VAPOR_API_URL)
    return {"status": "ok"}
