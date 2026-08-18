"""
Kirim hasil grading ke Vapor — satu-satunya jembatan ke database. Vapor
juga yang serve dashboard iPad, jadi begitu data sampai di sini otomatis
muncul di dashboard.

CATATAN ARSITEKTUR (2026-08-13): threshold grading & batch_id aktif TIDAK
di-fetch dari sini lagi. Vapor yang PUSH data itu ke backend Python lewat
POST /batch/activate (dipanggil begitu operator klik Start di iPad) --
lihat app/api/routes/batch.py & app/services/batch_state.py. Modul ini
sekarang cuma urusan kirim (bukan tarik) data ke Vapor.

send_grading_result() fail-safe: kalau Vapor tidak bisa dihubungi, return
False (bukan raise) -- ESP32-CAM tetap harus dapat response HTTP-nya
terlepas dari status Vapor.

Path "/hasil-sortir", header auth ("X-API-Key", bukan Authorization Bearer),
dan field payload (camelCase, gradeKelas pakai kode huruf A/B/C/EDIBLE/REJECT
bukan angka 1-5) sudah DIKONFIRMASI lewat testing curl langsung ke Vapor
production (Railway) tanggal 2026-08-18. Lihat juga GET /api/grades untuk
tabel referensi kelasGrading.
"""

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


async def send_grading_result(result: GradingResult) -> bool:
    """
    POST hasil grading ke VAPOR_API_URL, skema mengikuti tabel `hasil_sortir`
    (ERD_OranGo.svg) -- SENGAJA bikin payload sendiri di sini, bukan reuse
    GradingResult.to_dict() (itu skema internal buat response ESP32-CAM,
    field-nya beda: nama kolom Inggris + ada `factors`/`final_score` yang
    tidak ada kolomnya di hasil_sortir).

    Field yang TIDAK dikirim di sini (sengaja, sesuai keputusan 2026-08-13):
    - retail_grade_id: Vapor yang nentuin sendiri dari batch aktif, Python
      tidak perlu tahu/kirim.
    - final_score & factors: tidak ada kolomnya di hasil_sortir, cukup
      tersimpan di log Python (lihat grading_service.process_grading) kalau
      perlu audit breakdown skornya.

    Return True kalau sukses (2xx), False kalau gagal -- caller
    (grading_service.process_grading) yang putuskan mau retry atau cukup
    log saja; kegagalan di sini tidak boleh menggagalkan response ke ESP32,
    karena ESP32 harus tetap dapat hasil grading-nya secara langsung.

    Path, header auth, dan nama field payload (camelCase) sudah dikonfirmasi
    lewat testing langsung ke Vapor production -- lihat catatan di docstring
    modul di atas.
    """
    if not settings.VAPOR_API_URL:
        logger.warning("VAPOR_API_URL kosong, lewati pengiriman ke Vapor")
        return False

    payload = {
        "batchId": result.batch_id,
        "gradeKelas": _GRADE_KELAS[result.grade],
        "waktuScan": result.timestamp,
        "diameter": round(result.diameter_cm, 2),
        "berat": result.weight_grams,
        "warnaOranye": round(result.orange_percentage, 2),
        "bentukWajar": result.shape_normal,
    }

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
