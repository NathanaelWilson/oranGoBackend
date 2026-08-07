# Jeruk Grading Backend

Backend Python untuk sistem grading jeruk otomatis berbasis IoT.
Menerima foto + berat dari perangkat ESP32, mengolahnya dengan computer
vision (non-ML) untuk mendapatkan diameter dan persentase warna orange,
lalu menghitung grade (1-5) memakai algoritma weighted scoring.

## Arsitektur singkat

```
ESP32 C6 (+ ESP-CAM + load cell)
   │  HTTP POST: foto + berat
   ▼
Backend Python (repo ini)
   │  1. Computer vision  -> diameter (cm), % warna orange
   │  2. Grading algorithm -> weighted score -> grade 1-5
   ▼
   ├──► Vapor (Swift)  -> simpan ke database  -> serve dashboard ke iPad
   └──► ESP32           -> hasil balik, opsional untuk trigger aktuator sortir
```

Backend ini **tidak menyentuh database secara langsung**. Vapor adalah
satu-satunya jembatan ke DB, dan Vapor juga yang menyajikan data ke
aplikasi dashboard di iPad. Peran backend Python murni: terima data
mentah dari ESP32 -> proses -> kirim hasil terstruktur ke Vapor (dan
opsional balik ke ESP32).

## Struktur folder

```
app/
├── main.py            entry point FastAPI
├── config.py           konfigurasi terpusat (baca dari .env)
├── api/                HTTP layer: route + schema request/response
├── vision/             computer vision non-ML (diameter & %warna)
├── grading/             algoritma weighted scoring -> 5 grade
├── services/            orchestration: gabungkan vision + grading + integrations
├── integrations/        HTTP client ke Vapor & ESP32
├── models/               struktur data internal
├── storage/              simpan foto mentah lokal (audit/debug)
└── utils/                helper umum (logging, dll)

tests/                   unit test, dipisah per modul (vision, grading)
data/                     foto mentah & log runtime (di-gitignore)
scripts/                  script utilitas, misal kalibrasi kamera
```

Setiap file inti sudah berisi docstring penjelasan tanggung jawabnya dan
`TODO` di bagian yang belum diimplementasikan — struktur ini scaffold,
isi logic-nya menyusul.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # lalu sesuaikan isinya
```

## Menjalankan

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Cek service hidup:

```bash
curl http://localhost:8000/health
```

## Alur data yang diasumsikan

1. ESP32 kirim `POST /grade` (multipart/form-data) berisi file foto +
   field JSON metadata (`device_id`, `weight_grams`, `timestamp`, dst —
   lihat `app/api/schemas/request_schema.py`).
2. `services/grading_service.py` menjalankan pipeline: preprocessing ->
   segmentasi -> hitung diameter & %warna -> hitung weighted score ->
   grade.
3. Hasil dikirim ke Vapor lewat `integrations/vapor_client.py` (Vapor
   simpan ke DB & serve ke dashboard iPad).
4. Hasil juga dikembalikan langsung sebagai HTTP response ke ESP32, dan
   opsional dikirim ulang lewat `integrations/esp_client.py` kalau
   perlu skema callback terpisah (misal untuk trigger aktuator sortir).

## Menjalankan test

```bash
pytest
```

## Catatan implementasi

- Bobot grading ada di `app/grading/weights.py`, batas tiap grade ada
  di `app/grading/rules.py` — sengaja dipisah dari logic-nya di
  `grader.py` supaya gampang di-tuning.
- Kalibrasi pixel-ke-cm bisa statis lewat `.env`
  (`CAMERA_CALIBRATION_PX_PER_CM`) atau dinamis per-foto kalau ESP
  mengirim `reference_marker_diameter_cm` di request.
