"""
Endpoint utama: menerima foto + berat dari ESP32, lalu memicu proses
grading lewat grading_service.

Bentuk request yang diasumsikan: multipart/form-data
  - file "image"     -> foto JPEG dari ESP32-CAM
  - field "metadata"  -> JSON string berisi device_id, weight_grams, dll
    (lihat app/api/schemas/request_schema.py)

TODO: implementasi endpoint ini setelah schema & service selesai:
  1. parse dan validasi metadata dengan request_schema
  2. baca bytes foto
  3. panggil grading_service.process(...)
  4. kembalikan response sesuai response_schema
"""

from fastapi import APIRouter, UploadFile, File, Form

router = APIRouter(tags=["ingest"])


@router.post("/grade")
async def grade_orange(image: UploadFile = File(...), metadata: str = Form(...)):
    # TODO: panggil app.services.grading_service di sini
    raise NotImplementedError("Endpoint /grade belum diimplementasikan")
