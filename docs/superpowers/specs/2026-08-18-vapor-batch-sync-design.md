# Vapor Batch Sync & Resilient Grading Delivery — Design

Status: approved (2026-08-18)

## Context

Sesi ini kita berhasil connect backend Python ke Vapor (production, di-deploy ke
Railway) dan mengonfirmasi kontrak API sesungguhnya lewat testing `curl` langsung
(bukan asumsi dari ERD lagi):

- Base URL: `https://orangoserver-production.up.railway.app/api`
- Auth: header `X-API-Key: <key>` (bukan `Authorization: Bearer` seperti asumsi awal)
- `POST /hasil-sortir` — field JSON camelCase (`batchId`, `gradeKelas`, `waktuScan`,
  `diameter`, `berat`, `warnaOranye`, `bentukWajar`)
- `gradeKelas` adalah kode huruf, bukan angka: mapping `1→A, 2→B, 3→C, 4→EDIBLE, 5→REJECT`
  (dikonfirmasi lewat `GET /grades`)
- `GET /grades` — tabel referensi kelas grading
- `GET /aturan-threshold` — aturan threshold per `retailGrade`
- `GET /batches` — daftar batch (`kodeBatch`, `mulaiPada`, `selesaiPada`, `retailGrade`, `machine`)
- `POST /batch/activate`, `POST /batch/stop` — endpoint di sisi Python (bukan Vapor),
  sudah diperbaiki untuk terima payload camelCase dari Vapor (lewat `CamelModel` +
  `alias_generator=to_camel`, backward-compatible dengan snake_case)

Semua perubahan di atas sudah diimplementasikan di `app/integrations/vapor_client.py`
dan `app/api/routes/batch.py` sebelum spec ini ditulis.

## Masalah yang belum terselesaikan

`app/services/batch_state.py` adalah cache in-memory untuk batch_id + threshold
aktif, yang seharusnya diisi lewat Vapor **push** ke `POST /batch/activate`
begitu operator klik Start di iPad. Tapi:

1. Python berjalan **lokal**, di jaringan hotspot pribadi iPhone (bukan server
   publik). Vapor (di Railway, cloud publik) **tidak bisa** membuka koneksi
   masuk ke Python di belakang NAT hotspot — jadi push ini secara jaringan
   **tidak mungkin berhasil** dalam setup sekarang. Cache tidak akan pernah
   ter-update dari perubahan batch yang sesungguhnya terjadi di Vapor.
2. Kalau `send_grading_result()` gagal (Vapor/internet putus sesaat), payload
   hasil grading saat ini cuma di-log sebagai warning lalu **hilang** — tidak
   ada percobaan kirim ulang.

Deploy Python ke cloud **ditolak** sebagai solusi: ESP32-CAM & ESP32-C6 cuma
bisa dijangkau di jaringan hotspot lokal yang sama, jadi Python wajib tetap
berjalan di jaringan itu.

## Tujuan

- Python tahu batch aktif terbaru dari Vapor tanpa butuh koneksi masuk
  (inbound), mendekati real-time (target: jeda maksimal ~7-10 detik, sesuai
  rata-rata waktu satu siklus grading).
- Hasil grading yang gagal terkirim ke Vapor tidak langsung hilang -- dicoba
  kirim ulang otomatis sampai berhasil.
- Endpoint `/upload` (dipanggil ESP32-CAM) **tidak boleh** terhalang/melambat
  oleh proses sinkronisasi ini -- ESP32 harus tetap dapat respons HTTP cepat
  apa pun status Vapor.

## Non-goals (disengaja, keputusan eksplisit user)

- **Tidak** menyimpan retry queue ke disk. Kalau proses Python restart/crash
  saat masih ada data pending, data itu boleh hilang. Ini batasan yang
  disadari & diterima untuk sekarang, bisa ditingkatkan nanti (lihat "Future
  work").
- **Tidak** mendeploy Python ke cloud.

## Desain

### Task A -- Batch/Threshold Poller

Background task async, jalan tiap ~7-10 detik selama aplikasi hidup:

1. `GET /api/batches`, tentukan batch mana yang "sedang aktif" (perlu
   diverifikasi definisinya terhadap data asli saat implementasi -- dugaan
   awal: `selesaiPada == null` berarti belum selesai/aktif, cek langsung ke
   respons API sebelum diasumsikan benar, sama seperti proses verifikasi
   `hasil-sortir` sebelumnya).
2. Kalau ada batch aktif: ambil threshold terkait lewat `GET
   /api/aturan-threshold` (perlu diverifikasi cara menghubungkan batch ->
   threshold yang tepat, kemungkinan lewat field `retailGrade` yang muncul di
   kedua respons), lalu panggil `batch_state.activate_batch(...)`.
3. Kalau tidak ada batch aktif: panggil `batch_state.deactivate_batch()`
   (efeknya sama seperti `POST /batch/stop` sekarang).
4. Kalau request ke Vapor gagal (network/DB down): **biarkan cache seperti
   kondisi terakhir**, cukup log warning, coba lagi di interval berikutnya.
   Tidak reset ke default saat gagal -- gagal fetch beda dengan "tidak ada
   batch aktif".

`POST /batch/activate` & `/batch/stop` yang sudah ada **tetap dipertahankan**
(tidak dihapus) -- kalau suatu saat Vapor beneran bisa reach Python (misal
lewat tunnel), push tetap akan langsung meng-update cache yang sama tanpa
menunggu polling berikutnya.

### Task B -- Vapor Send Retry Queue

1. `send_grading_result()` di `vapor_client.py`, kalau gagal (return `False`),
   payload yang sudah dibentuk (bukan seluruh `GradingResult`) dimasukkan ke
   antrian in-memory (`asyncio.Queue` atau `list` + lock).
2. Background task terpisah jalan tiap beberapa detik: ambil item paling lama
   di antrian (FIFO), coba `POST /hasil-sortir` lagi.
   - Berhasil -> hapus dari antrian, lanjut ke item berikutnya.
   - Gagal lagi -> berhenti mencoba item berikutnya untuk siklus ini (asumsi:
     kalau satu gagal, kemungkinan besar semua gagal karena Vapor/network
     down, tidak perlu buang waktu coba semua), tunggu interval berikutnya.
3. In-memory murni -- restart/crash proses = antrian hilang (lihat
   Non-goals).

### Lifecycle & wiring

Kedua task dijalankan lewat FastAPI lifespan event di `app/main.py`
(`asyncio.create_task` saat startup, `task.cancel()` saat shutdown). Keduanya
pakai `httpx.AsyncClient` terpisah dari yang dipakai request per-buah, supaya
tidak saling blocking.

### Error handling

- Kegagalan Task A / Task B tidak boleh melempar exception yang bisa
  menjatuhkan seluruh aplikasi FastAPI -- dibungkus try/except per-siklus,
  log error, lanjut ke iterasi berikutnya.
- Endpoint `/upload` sama sekali tidak menunggu Task A/B -- keduanya berjalan
  independen di background, cache & queue cuma dibaca/ditulis, bukan
  di-await langsung dari request path.

## Testing

- Unit test Task B (retry queue): item masuk saat `send_grading_result` gagal,
  ke-flush & terhapus saat retry sukses, tetap ada di antrian saat retry gagal
  lagi -- pakai mock untuk `send_grading_result`, tidak menyentuh Vapor asli.
- Unit test Task A (poller): cache ter-update saat ada batch aktif, ter-reset
  saat tidak ada batch aktif, cache **tidak berubah** saat request ke Vapor
  gagal -- mock response `httpx`.
- Tidak ada integration test ke Vapor production asli (yang dipakai untuk
  eksplorasi manual sesi ini) -- supaya test suite tidak bergantung ke
  internet/Railway sungguhan.

## Open questions untuk diverifikasi saat implementasi

- Definisi pasti "batch aktif" dari `GET /api/batches` (dugaan: `selesaiPada
  == null`).
- Cara pasti menghubungkan satu batch ke baris threshold yang tepat di
  `GET /api/aturan-threshold` (dugaan: lewat `retailGrade.id`, tapi field ini
  perlu dicek konsisten muncul di kedua respons untuk batch yang benar-benar
  aktif).

## Future work (di luar scope spec ini)

- Persist retry queue ke disk/SQLite supaya tahan restart/crash proses.
- Kalau nanti Python dipindah ke jaringan yang reachable dari Vapor (misal
  lewat tunnel), evaluasi ulang apakah polling masih perlu atau cukup push
  saja.
