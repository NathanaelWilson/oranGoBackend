"""
Jembatan HTTP ke Vapor -- kirim hasil grading, dan (baru) fetch batch/threshold
buat polling cache (lihat app/services/batch_poller.py).

CATATAN ARSITEKTUR (2026-08-18): batch_state TIDAK lagi diisi cuma lewat push
Vapor (POST /batch/activate) -- Python di jaringan hotspot lokal, Vapor di
cloud publik, jadi Vapor TIDAK BISA membuka koneksi masuk ke Python. Cache
sekarang di-refresh lewat POLLING background (app/services/batch_poller.py,
pakai fetch_batches()/fetch_threshold_for_grade() di bawah). Endpoint push
POST /batch/activate & /batch/stop (app/api/routes/batch.py) tetap dipertahankan
untuk kompatibilitas kalau suatu saat jaringan berubah (lihat
docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md).

send_grading_result() fail-safe: kalau Vapor tidak bisa dihubungi, return
False (bukan raise) -- ESP32-CAM tetap harus dapat response HTTP-nya
terlepas dari status Vapor. Payload yang gagal terkirim dimasukkan ke retry
queue oleh caller (app/services/grading_service.py), lihat
app/services/vapor_retry_queue.py.

Path "/hasil-sortir", header auth ("X-API-Key", bukan Authorization Bearer),
dan field payload (camelCase, gradeKelas pakai kode huruf A/B/C/EDIBLE/REJECT
bukan angka 1-5) sudah DIKONFIRMASI lewat testing curl langsung ke Vapor
production (Railway) tanggal 2026-08-18. Lihat juga GET /api/grades untuk
tabel referensi kelasGrading.
"""

from typing import Optional

import httpx

from app.config import settings
from app.models.grading_result import GradingResult
from app.utils.logger import get_logger

logger = get_logger(__name__)


# Mapping grade 1-5 (Python, 1=terbaik) -> kelasGrading Vapor (dikonfirmasi
# lewat GET /api/grades tanggal 2026-08-18).
_GRADE_KELAS = {1: "A", 2: "B", 3: "C", 4: "EDIBLE", 5: "REJECT"}


def _auth_headers() -> dict:
    if settings.VAPOR_API_KEY:
        return {"X-API-Key": settings.VAPOR_API_KEY}
    return {}


async def fetch_batches() -> Optional[list]:
    """
    GET /api/batches -- daftar semua batch. Dipakai batch_poller buat cari
    batch yang lagi aktif (lihat app/services/batch_poller.py).

    Return None kalau gagal (network/HTTP/JSON error) -- caller HARUS
    membiarkan cache batch_state seperti kondisi terakhir, bukan reset,
    karena "gagal fetch" beda arti dengan "tidak ada batch aktif" (lihat
    docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md, Task A
    poin 4).
    """
    if not settings.VAPOR_API_URL:
        return None

    try:
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            response = await client.get(
                f"{settings.VAPOR_API_URL}/batches",
                headers=_auth_headers(),
            )
            response.raise_for_status()
            return response.json()
    except httpx.HTTPError as e:
        logger.warning("Gagal fetch /batches dari Vapor: %s", e)
        return None


async def fetch_threshold_for_grade(retail_grade_id: int) -> Optional[dict]:
    """
    GET /api/aturan-threshold, cari baris yang retailGrade.id == retail_grade_id.

    Return None kalau fetch gagal ATAU tidak ada baris yang cocok -- kedua
    kasus ini caller (batch_poller) perlakukan sama: biarkan cache
    batch_state seperti kondisi terakhir.
    """
    if not settings.VAPOR_API_URL:
        return None

    try:
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            response = await client.get(
                f"{settings.VAPOR_API_URL}/aturan-threshold",
                headers=_auth_headers(),
            )
            response.raise_for_status()
            rows = response.json()
    except httpx.HTTPError as e:
        logger.warning("Gagal fetch /aturan-threshold dari Vapor: %s", e)
        return None

    for row in rows:
        if (row.get("retailGrade") or {}).get("id") == retail_grade_id:
            return row
    return None


def build_hasil_sortir_payload(result: GradingResult) -> dict:
    """
    Bangun payload POST /hasil-sortir dari GradingResult, skema mengikuti
    tabel `hasil_sortir` (ERD_OranGo.svg) -- SENGAJA bikin payload sendiri
    di sini, bukan reuse GradingResult.to_dict() (itu skema internal buat
    response ESP32-CAM, field-nya beda: nama kolom Inggris + ada
    `factors`/`final_score` yang tidak ada kolomnya di hasil_sortir).

    Field yang TIDAK dikirim di sini (sengaja, sesuai keputusan 2026-08-13):
    - retail_grade_id: Vapor yang nentuin sendiri dari batch aktif, Python
      tidak perlu tahu/kirim.
    - final_score & factors: tidak ada kolomnya di hasil_sortir, cukup
      tersimpan di log Python (lihat grading_service.process_grading) kalau
      perlu audit breakdown skornya.

    Pure function (tidak ada I/O) -- dipisah dari send_hasil_sortir_payload()
    supaya payload yang gagal terkirim bisa dibentuk sekali lalu dimasukkan
    ke retry queue (app/services/vapor_retry_queue.py) tanpa perlu
    GradingResult lagi saat retry.
    """
    return {
        "batchId": result.batch_id,
        "gradeKelas": _GRADE_KELAS[result.grade],
        "waktuScan": result.timestamp,
        "diameter": round(result.diameter_cm, 2),
        "berat": result.weight_grams,
        "warnaOranye": round(result.orange_percentage, 2),
        "bentukWajar": result.shape_normal,
    }


async def send_hasil_sortir_payload(payload: dict) -> bool:
    """
    POST payload (hasil build_hasil_sortir_payload()) ke VAPOR_API_URL.

    Return True kalau sukses (2xx), False kalau gagal -- tidak raise,
    dipakai baik oleh send_grading_result() (jalur utama) maupun
    vapor_retry_queue (jalur retry), keduanya butuh caller yang memutuskan
    apa yang terjadi berikutnya, bukan exception yang menjalar.
    """
    if not settings.VAPOR_API_URL:
        logger.warning("VAPOR_API_URL kosong, lewati pengiriman ke Vapor")
        return False

    try:
        async with httpx.AsyncClient(timeout=10.0, trust_env=False) as client:
            response = await client.post(
                f"{settings.VAPOR_API_URL}/hasil-sortir",
                json=payload,
                headers=_auth_headers(),
            )
            response.raise_for_status()
            return True
    except httpx.HTTPError as e:
        logger.error("Gagal kirim hasil grading ke Vapor: %s", e)
        return False


async def send_grading_result(result: GradingResult) -> bool:
    """
    Jalur utama: bangun payload dari GradingResult lalu kirim. Wrapper tipis
    di atas build_hasil_sortir_payload() + send_hasil_sortir_payload() --
    lihat docstring keduanya untuk detail skema/fail-safe.

    Return True kalau sukses (2xx), False kalau gagal -- caller
    (grading_service.process_grading) yang putuskan mau retry (masukkan ke
    vapor_retry_queue) atau cukup log saja; kegagalan di sini tidak boleh
    menggagalkan response ke ESP32, karena ESP32 harus tetap dapat hasil
    grading-nya secara langsung.
    """
    payload = build_hasil_sortir_payload(result)
    return await send_hasil_sortir_payload(payload)
