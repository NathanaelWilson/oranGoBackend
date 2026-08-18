# Vapor Batch Sync & Resilient Grading Delivery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the Python backend learn Vapor's active batch/threshold via polling (since Vapor on public cloud cannot push to Python behind a hotspot NAT), and never silently drop a grading result that failed to reach Vapor.

**Architecture:** Two independent `asyncio` background tasks started from FastAPI's `lifespan`: a batch/threshold poller that refreshes `app/services/batch_state.py`'s cache every ~8s from `GET /batches` + `GET /aturan-threshold`, and a retry worker that flushes an in-memory FIFO queue of failed `hasil-sortir` payloads back to Vapor every ~8s. Both read/write shared in-memory state only — the `/upload` request path never awaits either of them.

**Tech Stack:** Python 3.13, FastAPI, httpx (`AsyncClient`), pytest + pytest-asyncio (`asyncio_mode = auto`), `unittest.mock` (`AsyncMock`/`patch`) for mocking HTTP calls in tests — no new dependencies.

## Global Constraints

- No disk persistence for the retry queue — in-memory only, data loss on crash/restart is accepted (spec Non-goals).
- No cloud deployment of the Python backend (spec Non-goals).
- Poll/retry interval ~7-10s, matching average grading-cycle time (spec Goals) — default 8s, configurable via env var.
- `/upload` (ESP32-CAM) must never be slowed or blocked by polling/retry — both tasks run independently in the background (spec Goals, Error handling).
- Task A (poller) failures must leave `batch_state` cache untouched, never reset to default (spec Task A, point 4).
- Task B (retry) stops the whole flush cycle on the first failed item, not just skip it (spec Task B, point 2).
- Every background-task cycle is wrapped in try/except so one bad iteration can't crash the loop or the app (spec Error handling).
- No test may hit the real Vapor production server — all Vapor calls are mocked in tests (spec Testing).
- Existing public function signatures/behavior (`send_grading_result`, `ThresholdConfig.from_vapor_response`, `batch_state.*`) must keep working for existing callers unless a task explicitly changes them.

---

### Task 1: Isolate integration test from real Vapor credentials

**Files:**
- Modify: `tests/test_pipeline_integration.py`

**Interfaces:**
- Consumes: `app.config.settings` (existing `VAPOR_API_URL` attribute).
- Produces: nothing new — this is a safety fix only.

Since `.env` now holds real production Vapor credentials, `test_process_grading_end_to_end` would silently start writing real rows to the production DB every test run. Force it back to the original "Vapor unreachable" scenario regardless of `.env` contents.

- [ ] **Step 1: Update the test to force `VAPOR_API_URL` empty via monkeypatch**

Replace the full contents of `tests/test_pipeline_integration.py` with:

```python
"""
Test integrasi: pastikan seluruh pipeline grading (services/grading_service.py)
jalan dari bytes foto mentah sampai GradingResult, tanpa error di setiap
tahap (preprocessing -> segmentasi -> ukur -> grading).

Pengiriman ke Vapor sengaja dipaksa gagal lewat monkeypatch (VAPOR_API_URL="")
supaya test ini TIDAK PERNAH menyentuh Vapor production asli, walau .env
lokal berisi credential asli -- process_grading harus tetap mengembalikan
hasil walau Vapor down/tidak dikonfigurasi.
"""

import os
import pytest

from app.config import settings
from app.services.grading_service import process_grading

SAMPLE_IMAGE = os.path.join(
    os.path.dirname(__file__), "sample_images", "jeruk_1.jpeg"
)


@pytest.mark.asyncio
async def test_process_grading_end_to_end(monkeypatch):
    monkeypatch.setattr(settings, "VAPOR_API_URL", "")

    with open(SAMPLE_IMAGE, "rb") as f:
        image_bytes = f.read()

    result = await process_grading(
        image_bytes_1=image_bytes,
        image_bytes_2=image_bytes,
        device_id="esp32-integration-test",
        timestamp="2026-08-11T10:00:00Z",
        weight_grams=120.0,
    )

    assert result.grade in (1, 2, 3, 4, 5)
    assert 0.0 <= result.final_score <= 1.0
    assert result.diameter_cm >= 0.0
    assert 0.0 <= result.orange_percentage <= 100.0
    assert set(result.factor_scores.keys()) == {"size", "color", "weight"}
```

- [ ] **Step 2: Run the test to confirm it still passes**

Run: `pytest tests/test_pipeline_integration.py -v`
Expected: PASS (this only changes how Vapor failure is forced, not the assertions)

- [ ] **Step 3: Commit**

```bash
git add tests/test_pipeline_integration.py
git commit -m "test: force integration test to bypass real Vapor credentials"
```

---

### Task 2: Fix `ThresholdConfig.from_vapor_response` to expect camelCase keys

**Files:**
- Modify: `app/models/threshold_config.py:49-70`
- Modify: `app/api/routes/batch.py:71`
- Modify: `tests/test_grading/test_grader.py:155-169`

**Interfaces:**
- Consumes: nothing new.
- Produces: `ThresholdConfig.from_vapor_response(data: dict) -> ThresholdConfig` now expects `data` keyed by `diameterMin`, `diameterMaks`, `beratMin`, `beratMaks`, `warnaOranye` (matches real `GET /api/aturan-threshold` response confirmed via curl 2026-08-18). Later tasks (batch_poller) rely on this camelCase contract.

Real Vapor `GET /api/aturan-threshold` returns camelCase field names (confirmed via curl: `{"retailGrade":{"id":1},"warnaOranye":90,"beratMin":115,"beratMaks":150,"diameterMaks":7,"diameterMin":5.8,"id":1}`), but `from_vapor_response` currently expects snake_case — this is a latent `KeyError` bug.

- [ ] **Step 1: Update the existing unit test to camelCase input**

In `tests/test_grading/test_grader.py`, replace the `test_threshold_config_from_vapor_response_maps_fields` function (lines 155-169) with:

```python
def test_threshold_config_from_vapor_response_maps_fields():
    cfg = ThresholdConfig.from_vapor_response({
        "diameterMin": "5.0",
        "diameterMaks": "9.0",
        "beratMin": "70.0",
        "beratMaks": "200.0",
        "warnaOranye": "40.0",
    })
    assert cfg.size_min_cm == 5.0
    assert cfg.size_max_cm == 9.0
    assert cfg.weight_min_g == 70.0
    assert cfg.weight_max_g == 200.0
    assert cfg.color_min_pct == 40.0
    # color_max_pct tidak ada kolomnya di Vapor -- tetap fallback ke rules.py
    assert cfg.color_max_pct == rules.COLOR_MAX_PCT
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_grading/test_grader.py::test_threshold_config_from_vapor_response_maps_fields -v`
Expected: FAIL with `KeyError: 'diameterMin'`

- [ ] **Step 3: Fix `from_vapor_response` to read camelCase keys**

In `app/models/threshold_config.py`, replace the `from_vapor_response` classmethod (lines 49-70) with:

```python
    @classmethod
    def from_vapor_response(cls, data: dict) -> "ThresholdConfig":
        """
        Parse response GET /api/aturan-threshold dari Vapor.

        Field camelCase (dikonfirmasi lewat curl langsung ke Vapor production
        tanggal 2026-08-18): diameterMin, diameterMaks, beratMin, beratMaks,
        warnaOranye. color_max_pct TIDAK ada di skema Vapor -- tetap pakai
        rules.COLOR_MAX_PCT (lihat catatan modul di atas).
        """
        return cls(
            size_min_cm=float(data["diameterMin"]),
            size_max_cm=float(data["diameterMaks"]),
            weight_min_g=float(data["beratMin"]),
            weight_max_g=float(data["beratMaks"]),
            color_min_pct=float(data["warnaOranye"]),
            color_max_pct=rules.COLOR_MAX_PCT,
        )
```

Also update the module docstring's "Sumbernya bisa dua" note (lines 6-20) — replace the `CATATAN PENTING` paragraph's opening reference to snake_case field names with a camelCase one:

Find this line in the module docstring:
```
CATATAN PENTING: skema `aturan_threshold` di Vapor cuma punya SATU kolom
`warna_oranye` (bukan pasangan min/max seperti diameter_min/diameter_maks
atau berat_min/berat_maks). Diasumsikan itu representasi COLOR_MIN_PCT
```

Replace with:
```
CATATAN PENTING: skema `aturan_threshold` di Vapor cuma punya SATU kolom
`warnaOranye` (bukan pasangan min/max seperti diameterMin/diameterMaks
atau beratMin/beratMaks). Diasumsikan itu representasi COLOR_MIN_PCT
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `pytest tests/test_grading/test_grader.py::test_threshold_config_from_vapor_response_maps_fields -v`
Expected: PASS

- [ ] **Step 5: Fix the call site in `batch.py` to output camelCase**

In `app/api/routes/batch.py`, in `activate_batch` (line 71), change:

```python
    threshold = ThresholdConfig.from_vapor_response(payload.threshold.model_dump())
```

to:

```python
    threshold = ThresholdConfig.from_vapor_response(payload.threshold.model_dump(by_alias=True))
```

`model_dump(by_alias=True)` always outputs the camelCase alias regardless of whether the request body was sent as camelCase or snake_case (`populate_by_name=True` handles the input side), so this keeps `tests/test_api/test_batch.py`'s existing snake_case test payloads passing unchanged.

- [ ] **Step 6: Run the full existing batch test file to confirm no regression**

Run: `pytest tests/test_api/test_batch.py -v`
Expected: PASS (all 5 existing tests)

- [ ] **Step 7: Commit**

```bash
git add app/models/threshold_config.py app/api/routes/batch.py tests/test_grading/test_grader.py
git commit -m "fix: ThresholdConfig.from_vapor_response now expects camelCase keys"
```

---

### Task 3: Add poll/retry interval settings

**Files:**
- Modify: `app/config.py`
- Modify: `.env`

**Interfaces:**
- Consumes: nothing new.
- Produces: `settings.BATCH_POLL_INTERVAL_SECONDS: int` (default `8`) and `settings.VAPOR_RETRY_INTERVAL_SECONDS: int` (default `8`) — consumed by Task 7 (`batch_poller.run_poller`) and Task 5 (`vapor_retry_queue.run_retry_worker`).

- [ ] **Step 1: Add the two settings to `app/config.py`**

In `app/config.py`, add after the `VAPOR_API_KEY` line (line 25):

```python
    # --- Interval polling batch/threshold & retry kirim ke Vapor (detik) ---
    # ~7-10 detik, mendekati rata-rata satu siklus grading (lihat
    # docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md).
    BATCH_POLL_INTERVAL_SECONDS: int = int(os.getenv("BATCH_POLL_INTERVAL_SECONDS", "8"))
    VAPOR_RETRY_INTERVAL_SECONDS: int = int(os.getenv("VAPOR_RETRY_INTERVAL_SECONDS", "8"))
```

- [ ] **Step 2: Document the new vars in `.env`**

In `.env`, add after the `VAPOR_API_KEY=` line:

```
# --- Interval polling batch/threshold & retry kirim hasil grading (detik) ---
# Aman dibiarkan default (8 detik) -- lihat
# docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md.
BATCH_POLL_INTERVAL_SECONDS=8
VAPOR_RETRY_INTERVAL_SECONDS=8
```

- [ ] **Step 3: Verify the settings load correctly**

Run: `python3 -c "from app.config import settings; print(settings.BATCH_POLL_INTERVAL_SECONDS, settings.VAPOR_RETRY_INTERVAL_SECONDS)"`
Expected output: `8 8`

- [ ] **Step 4: Commit**

```bash
git add app/config.py .env
git commit -m "feat: add configurable batch poll & Vapor retry intervals"
```

---

### Task 4: Extend `vapor_client.py` with fetch functions and a testable send split

**Files:**
- Modify: `app/integrations/vapor_client.py`
- Create: `tests/test_integrations/__init__.py`
- Create: `tests/test_integrations/test_vapor_client.py`

**Interfaces:**
- Consumes: `settings.VAPOR_API_URL`, `settings.VAPOR_API_KEY` (existing).
- Produces:
  - `async fetch_batches() -> Optional[list[dict]]` — `None` on any failure (network/HTTP/decode).
  - `async fetch_threshold_for_grade(retail_grade_id: int) -> Optional[dict]` — `None` if fetch fails OR no row matches that grade id.
  - `build_hasil_sortir_payload(result: GradingResult) -> dict` — pure, no I/O (used by Task 6's retry-queue wiring).
  - `async send_hasil_sortir_payload(payload: dict) -> bool` — the actual POST, reusable by both `send_grading_result` and the retry queue (Task 5).
  - `async send_grading_result(result: GradingResult) -> bool` — unchanged signature/behavior, now a thin wrapper around the two functions above.

- [ ] **Step 1: Create the test directory init file**

Create `tests/test_integrations/__init__.py` with empty content (matches the existing `tests/test_api/__init__.py` pattern).

- [ ] **Step 2: Write the failing tests**

Create `tests/test_integrations/test_vapor_client.py`:

```python
"""
Test untuk app.integrations.vapor_client -- fetch_batches(),
fetch_threshold_for_grade(), build_hasil_sortir_payload(),
send_hasil_sortir_payload(), send_grading_result(). httpx.AsyncClient
di-mock di semua test, tidak ada request ke Vapor production asli.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.integrations import vapor_client
from app.models.grading_result import GradingResult


def _patch_client(json_data=None, raise_error=None):
    """
    Ganti httpx.AsyncClient dengan mock: .get()/.post() balikin response
    yang .json()-nya json_data, atau raise_for_status() raise raise_error
    kalau diisi (simulasi network/HTTP error).
    """
    mock_response = MagicMock()
    mock_response.json.return_value = json_data
    if raise_error is not None:
        mock_response.raise_for_status.side_effect = raise_error
    else:
        mock_response.raise_for_status.return_value = None

    mock_instance = AsyncMock()
    mock_instance.get.return_value = mock_response
    mock_instance.post.return_value = mock_response

    mock_client_cm = AsyncMock()
    mock_client_cm.__aenter__.return_value = mock_instance
    mock_client_cm.__aexit__.return_value = False

    return patch("app.integrations.vapor_client.httpx.AsyncClient", return_value=mock_client_cm)


def _sample_grading_result(grade=2):
    return GradingResult(
        device_id="esp32cam-01",
        batch_id=1,
        timestamp="2026-08-18T11:00:00Z",
        diameter_cm=7.8,
        orange_percentage=82.0,
        weight_grams=155.0,
        factor_scores={},
        final_score=0.85,
        grade=grade,
        shape_normal=True,
    )


@pytest.mark.asyncio
async def test_fetch_batches_returns_list_on_success():
    fake_batches = [{"id": 1, "selesaiPada": None, "mulaiPada": "2026-08-18T00:00:00Z"}]
    with _patch_client(json_data=fake_batches):
        result = await vapor_client.fetch_batches()
    assert result == fake_batches


@pytest.mark.asyncio
async def test_fetch_batches_returns_none_on_http_error():
    with _patch_client(raise_error=httpx.ConnectError("boom")):
        result = await vapor_client.fetch_batches()
    assert result is None


@pytest.mark.asyncio
async def test_fetch_threshold_for_grade_finds_matching_row():
    fake_rows = [
        {"retailGrade": {"id": 1}, "diameterMin": 5.8, "diameterMaks": 7.0,
         "beratMin": 115.0, "beratMaks": 150.0, "warnaOranye": 90.0},
        {"retailGrade": {"id": 2}, "diameterMin": 4.0, "diameterMaks": 5.0,
         "beratMin": 80.0, "beratMaks": 110.0, "warnaOranye": 70.0},
    ]
    with _patch_client(json_data=fake_rows):
        result = await vapor_client.fetch_threshold_for_grade(2)
    assert result["beratMin"] == 80.0


@pytest.mark.asyncio
async def test_fetch_threshold_for_grade_returns_none_when_not_found():
    fake_rows = [{"retailGrade": {"id": 1}, "diameterMin": 5.8}]
    with _patch_client(json_data=fake_rows):
        result = await vapor_client.fetch_threshold_for_grade(99)
    assert result is None


@pytest.mark.asyncio
async def test_fetch_threshold_for_grade_returns_none_on_http_error():
    with _patch_client(raise_error=httpx.ConnectError("boom")):
        result = await vapor_client.fetch_threshold_for_grade(1)
    assert result is None


def test_build_hasil_sortir_payload_maps_fields_and_grade_kelas():
    result = _sample_grading_result(grade=2)
    payload = vapor_client.build_hasil_sortir_payload(result)
    assert payload == {
        "batchId": 1,
        "gradeKelas": "B",
        "waktuScan": "2026-08-18T11:00:00Z",
        "diameter": 7.8,
        "berat": 155.0,
        "warnaOranye": 82.0,
        "bentukWajar": True,
    }


@pytest.mark.asyncio
async def test_send_hasil_sortir_payload_returns_true_on_success():
    with _patch_client(json_data={"id": 99}):
        sent = await vapor_client.send_hasil_sortir_payload({"batchId": 1})
    assert sent is True


@pytest.mark.asyncio
async def test_send_hasil_sortir_payload_returns_false_on_http_error():
    with _patch_client(raise_error=httpx.ConnectError("boom")):
        sent = await vapor_client.send_hasil_sortir_payload({"batchId": 1})
    assert sent is False


@pytest.mark.asyncio
async def test_send_grading_result_still_works_end_to_end():
    result = _sample_grading_result(grade=1)
    with _patch_client(json_data={"id": 1}):
        sent = await vapor_client.send_grading_result(result)
    assert sent is True
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `pytest tests/test_integrations/test_vapor_client.py -v`
Expected: FAIL — `AttributeError: module 'app.integrations.vapor_client' has no attribute 'fetch_batches'` (and similar for the other new names)

- [ ] **Step 4: Replace `app/integrations/vapor_client.py` with the extended implementation**

Replace the full contents of `app/integrations/vapor_client.py` with:

```python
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
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `pytest tests/test_integrations/test_vapor_client.py -v`
Expected: PASS (all 8 tests)

- [ ] **Step 6: Run the full existing suite to confirm no regression**

Run: `pytest -v`
Expected: PASS (all existing tests, since `send_grading_result`'s external signature/behavior is unchanged)

- [ ] **Step 7: Commit**

```bash
git add app/integrations/vapor_client.py tests/test_integrations/
git commit -m "feat: add Vapor fetch_batches/fetch_threshold_for_grade, split send into build+send"
```

---

### Task 5: Create the in-memory Vapor send retry queue

**Files:**
- Create: `app/services/vapor_retry_queue.py`
- Create: `tests/test_services/__init__.py`
- Create: `tests/test_services/test_vapor_retry_queue.py`

**Interfaces:**
- Consumes: `app.integrations.vapor_client.send_hasil_sortir_payload(payload: dict) -> bool` (Task 4).
- Produces:
  - `enqueue(payload: dict) -> None`
  - `queue_size() -> int`
  - `async flush_once() -> None` — sends oldest-first, stops the whole cycle on first failure (spec Task B point 2).
  - `async run_retry_worker(interval_seconds: int) -> None` — infinite loop, `flush_once()` wrapped in try/except, then `asyncio.sleep(interval_seconds)`. Consumed by Task 9 (`main.py` lifespan).
- Used by Task 6 (`grading_service.py` enqueues on send failure).

- [ ] **Step 1: Create the test directory init file**

Create `tests/test_services/__init__.py` with empty content.

- [ ] **Step 2: Write the failing tests**

Create `tests/test_services/test_vapor_retry_queue.py`:

```python
"""
Test untuk app.services.vapor_retry_queue -- antrian in-memory buat hasil
grading yang gagal terkirim ke Vapor. send_hasil_sortir_payload() di-mock,
tidak ada request ke Vapor production asli.
"""

from unittest.mock import AsyncMock, patch

import pytest

from app.services import vapor_retry_queue


@pytest.fixture(autouse=True)
def reset_queue():
    """Pastikan tiap test mulai & selesai dari antrian kosong."""
    vapor_retry_queue._queue.clear()
    yield
    vapor_retry_queue._queue.clear()


def test_enqueue_adds_payload_to_queue():
    vapor_retry_queue.enqueue({"batchId": 1})
    assert vapor_retry_queue.queue_size() == 1


@pytest.mark.asyncio
async def test_flush_once_removes_payload_on_success():
    vapor_retry_queue.enqueue({"batchId": 1})
    with patch(
        "app.services.vapor_retry_queue.send_hasil_sortir_payload",
        new=AsyncMock(return_value=True),
    ):
        await vapor_retry_queue.flush_once()
    assert vapor_retry_queue.queue_size() == 0


@pytest.mark.asyncio
async def test_flush_once_keeps_payload_on_failure():
    vapor_retry_queue.enqueue({"batchId": 1})
    with patch(
        "app.services.vapor_retry_queue.send_hasil_sortir_payload",
        new=AsyncMock(return_value=False),
    ):
        await vapor_retry_queue.flush_once()
    assert vapor_retry_queue.queue_size() == 1


@pytest.mark.asyncio
async def test_flush_once_stops_at_first_failure_keeps_rest_in_order():
    vapor_retry_queue.enqueue({"batchId": 1})
    vapor_retry_queue.enqueue({"batchId": 2})
    mock_send = AsyncMock(return_value=False)
    with patch("app.services.vapor_retry_queue.send_hasil_sortir_payload", new=mock_send):
        await vapor_retry_queue.flush_once()
    assert vapor_retry_queue.queue_size() == 2
    mock_send.assert_awaited_once_with({"batchId": 1})


@pytest.mark.asyncio
async def test_flush_once_sends_multiple_on_success():
    vapor_retry_queue.enqueue({"batchId": 1})
    vapor_retry_queue.enqueue({"batchId": 2})
    with patch(
        "app.services.vapor_retry_queue.send_hasil_sortir_payload",
        new=AsyncMock(return_value=True),
    ):
        await vapor_retry_queue.flush_once()
    assert vapor_retry_queue.queue_size() == 0


@pytest.mark.asyncio
async def test_run_retry_worker_survives_flush_exception(monkeypatch):
    """
    Satu siklus gagal (exception di flush_once) tidak boleh menjatuhkan
    loop -- worker harus lanjut ke iterasi berikutnya (spec: Error handling).
    Dites dengan cancel loop setelah 1 iterasi lewat asyncio.CancelledError.
    """
    import asyncio

    call_count = 0

    async def _boom():
        nonlocal call_count
        call_count += 1
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(vapor_retry_queue, "flush_once", _boom)

    async def _fast_sleep(_seconds):
        raise asyncio.CancelledError()

    monkeypatch.setattr(vapor_retry_queue.asyncio, "sleep", _fast_sleep)

    with pytest.raises(asyncio.CancelledError):
        await vapor_retry_queue.run_retry_worker(interval_seconds=8)

    assert call_count == 1
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `pytest tests/test_services/test_vapor_retry_queue.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.vapor_retry_queue'`

- [ ] **Step 4: Implement `app/services/vapor_retry_queue.py`**

Create `app/services/vapor_retry_queue.py`:

```python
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
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `pytest tests/test_services/test_vapor_retry_queue.py -v`
Expected: PASS (all 6 tests)

- [ ] **Step 6: Commit**

```bash
git add app/services/vapor_retry_queue.py tests/test_services/
git commit -m "feat: add in-memory retry queue for failed Vapor sends"
```

---

### Task 6: Wire the retry queue into the grading pipeline

**Files:**
- Modify: `app/services/grading_service.py:21-23` (imports), `:131-133` (send block)
- Modify: `tests/test_pipeline_integration.py`

**Interfaces:**
- Consumes: `app.integrations.vapor_client.build_hasil_sortir_payload(result) -> dict` (Task 4), `app.services.vapor_retry_queue.enqueue(payload) -> None` / `queue_size() -> int` (Task 5).
- Produces: nothing new — this is a wiring task.

- [ ] **Step 1: Add a failing test asserting enqueue-on-failure behavior**

In `tests/test_pipeline_integration.py`, add an autouse fixture to reset the retry queue and a new test. Replace the full file contents with:

```python
"""
Test integrasi: pastikan seluruh pipeline grading (services/grading_service.py)
jalan dari bytes foto mentah sampai GradingResult, tanpa error di setiap
tahap (preprocessing -> segmentasi -> ukur -> grading).

Pengiriman ke Vapor sengaja dipaksa gagal lewat monkeypatch (VAPOR_API_URL="")
supaya test ini TIDAK PERNAH menyentuh Vapor production asli, walau .env
lokal berisi credential asli -- process_grading harus tetap mengembalikan
hasil walau Vapor down/tidak dikonfigurasi, dan payload yang gagal terkirim
harus masuk ke retry queue (app.services.vapor_retry_queue).
"""

import os
import pytest

from app.config import settings
from app.services import vapor_retry_queue
from app.services.grading_service import process_grading

SAMPLE_IMAGE = os.path.join(
    os.path.dirname(__file__), "sample_images", "jeruk_1.jpeg"
)


@pytest.fixture(autouse=True)
def reset_retry_queue():
    vapor_retry_queue._queue.clear()
    yield
    vapor_retry_queue._queue.clear()


@pytest.mark.asyncio
async def test_process_grading_end_to_end(monkeypatch):
    monkeypatch.setattr(settings, "VAPOR_API_URL", "")

    with open(SAMPLE_IMAGE, "rb") as f:
        image_bytes = f.read()

    result = await process_grading(
        image_bytes_1=image_bytes,
        image_bytes_2=image_bytes,
        device_id="esp32-integration-test",
        timestamp="2026-08-11T10:00:00Z",
        weight_grams=120.0,
    )

    assert result.grade in (1, 2, 3, 4, 5)
    assert 0.0 <= result.final_score <= 1.0
    assert result.diameter_cm >= 0.0
    assert 0.0 <= result.orange_percentage <= 100.0
    assert set(result.factor_scores.keys()) == {"size", "color", "weight"}


@pytest.mark.asyncio
async def test_process_grading_enqueues_payload_when_vapor_send_fails(monkeypatch):
    monkeypatch.setattr(settings, "VAPOR_API_URL", "")

    with open(SAMPLE_IMAGE, "rb") as f:
        image_bytes = f.read()

    await process_grading(
        image_bytes_1=image_bytes,
        image_bytes_2=image_bytes,
        device_id="esp32-integration-test",
        timestamp="2026-08-11T10:00:00Z",
        weight_grams=120.0,
    )

    assert vapor_retry_queue.queue_size() == 1
```

- [ ] **Step 2: Run the new test to verify it fails**

Run: `pytest tests/test_pipeline_integration.py::test_process_grading_enqueues_payload_when_vapor_send_fails -v`
Expected: FAIL — `AssertionError: assert 0 == 1`

- [ ] **Step 3: Wire `grading_service.py` to enqueue on failure**

In `app/services/grading_service.py`, change the import block (line 21-23) from:

```python
from app.integrations.vapor_client import send_grading_result
from app.integrations.esp_client import notify_esp
from app.services import batch_state
```

to:

```python
from app.integrations.vapor_client import send_grading_result, build_hasil_sortir_payload
from app.integrations.esp_client import notify_esp
from app.services import batch_state, vapor_retry_queue
```

Then change the send block (lines 131-133) from:

```python
    sent = await send_grading_result(result)
    if not sent:
        logger.warning("Hasil grading device=%s belum tersimpan di Vapor", device_id)
```

to:

```python
    sent = await send_grading_result(result)
    if not sent:
        vapor_retry_queue.enqueue(build_hasil_sortir_payload(result))
        logger.warning(
            "Hasil grading device=%s belum tersimpan di Vapor, dimasukkan ke "
            "retry queue (ukuran queue=%d)",
            device_id, vapor_retry_queue.queue_size(),
        )
```

- [ ] **Step 4: Run both integration tests to verify they pass**

Run: `pytest tests/test_pipeline_integration.py -v`
Expected: PASS (both tests)

- [ ] **Step 5: Run the full suite to confirm no regression**

Run: `pytest -v`
Expected: PASS (all tests)

- [ ] **Step 6: Commit**

```bash
git add app/services/grading_service.py tests/test_pipeline_integration.py
git commit -m "feat: enqueue failed Vapor sends into retry queue from grading pipeline"
```

---

### Task 7: Create the batch/threshold poller

**Files:**
- Create: `app/services/batch_poller.py`
- Create: `tests/test_services/test_batch_poller.py`

**Interfaces:**
- Consumes: `app.integrations.vapor_client.fetch_batches() -> Optional[list[dict]]`, `fetch_threshold_for_grade(retail_grade_id) -> Optional[dict]` (Task 4); `app.services.batch_state.get_active_batch_id/get_active_threshold/activate_batch/deactivate_batch` (existing); `app.models.threshold_config.ThresholdConfig.from_vapor_response` (Task 2).
- Produces:
  - `async poll_once() -> None` — one polling cycle.
  - `async run_poller(interval_seconds: int) -> None` — infinite loop, consumed by Task 9 (`main.py` lifespan).

- [ ] **Step 1: Write the failing tests**

Create `tests/test_services/test_batch_poller.py`:

```python
"""
Test untuk app.services.batch_poller -- poll_once() nge-update batch_state
cache berdasarkan GET /batches + GET /aturan-threshold. vapor_client
di-mock, tidak ada request ke Vapor production asli.
"""

from unittest.mock import AsyncMock, patch

import pytest

from app.services import batch_poller, batch_state
from app.models.threshold_config import ThresholdConfig


@pytest.fixture(autouse=True)
def reset_batch_state():
    batch_state.deactivate_batch()
    yield
    batch_state.deactivate_batch()


FAKE_THRESHOLD_ROW = {
    "retailGrade": {"id": 1},
    "diameterMin": 5.8, "diameterMaks": 7.0,
    "beratMin": 115.0, "beratMaks": 150.0,
    "warnaOranye": 90.0,
}


@pytest.mark.asyncio
async def test_poll_once_activates_batch_when_active_batch_found():
    fake_batches = [
        {"id": 5, "selesaiPada": None, "mulaiPada": "2026-08-18T09:00:00Z",
         "retailGrade": {"id": 1}},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)), \
         patch("app.services.batch_poller.fetch_threshold_for_grade", new=AsyncMock(return_value=FAKE_THRESHOLD_ROW)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 5
    threshold = batch_state.get_active_threshold()
    assert threshold.size_min_cm == 5.8
    assert threshold.weight_min_g == 115.0


@pytest.mark.asyncio
async def test_poll_once_deactivates_when_no_active_batch():
    batch_state.activate_batch(1, ThresholdConfig.default())
    fake_batches = [
        {"id": 5, "selesaiPada": "2026-08-18T09:00:00Z", "mulaiPada": "2026-08-17T09:00:00Z",
         "retailGrade": {"id": 1}},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() is None


@pytest.mark.asyncio
async def test_poll_once_picks_most_recently_started_when_multiple_active():
    fake_batches = [
        {"id": 1, "selesaiPada": None, "mulaiPada": "2026-08-17T09:00:00Z", "retailGrade": {"id": 1}},
        {"id": 2, "selesaiPada": None, "mulaiPada": "2026-08-18T09:00:00Z", "retailGrade": {"id": 1}},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)), \
         patch("app.services.batch_poller.fetch_threshold_for_grade", new=AsyncMock(return_value=FAKE_THRESHOLD_ROW)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 2


@pytest.mark.asyncio
async def test_poll_once_leaves_cache_unchanged_when_fetch_batches_fails():
    batch_state.activate_batch(9, ThresholdConfig.default())
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=None)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 9


@pytest.mark.asyncio
async def test_poll_once_leaves_cache_unchanged_when_threshold_fetch_fails():
    batch_state.activate_batch(9, ThresholdConfig.default())
    fake_batches = [
        {"id": 5, "selesaiPada": None, "mulaiPada": "2026-08-18T09:00:00Z", "retailGrade": {"id": 1}},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)), \
         patch("app.services.batch_poller.fetch_threshold_for_grade", new=AsyncMock(return_value=None)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 9


@pytest.mark.asyncio
async def test_poll_once_skips_update_when_active_batch_has_no_retail_grade():
    batch_state.activate_batch(9, ThresholdConfig.default())
    fake_batches = [
        {"id": 5, "selesaiPada": None, "mulaiPada": "2026-08-18T09:00:00Z", "retailGrade": None},
    ]
    with patch("app.services.batch_poller.fetch_batches", new=AsyncMock(return_value=fake_batches)):
        await batch_poller.poll_once()

    assert batch_state.get_active_batch_id() == 9


@pytest.mark.asyncio
async def test_run_poller_survives_poll_once_exception(monkeypatch):
    """
    Satu siklus gagal (exception di poll_once) tidak boleh menjatuhkan
    loop -- poller harus lanjut ke iterasi berikutnya (spec: Error handling).
    """
    import asyncio

    call_count = 0

    async def _boom():
        nonlocal call_count
        call_count += 1
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(batch_poller, "poll_once", _boom)

    async def _fast_sleep(_seconds):
        raise asyncio.CancelledError()

    monkeypatch.setattr(batch_poller.asyncio, "sleep", _fast_sleep)

    with pytest.raises(asyncio.CancelledError):
        await batch_poller.run_poller(interval_seconds=8)

    assert call_count == 1
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `pytest tests/test_services/test_batch_poller.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.batch_poller'`

- [ ] **Step 3: Implement `app/services/batch_poller.py`**

Create `app/services/batch_poller.py`:

```python
"""
Background poller: refresh app.services.batch_state (cache batch_id +
threshold aktif) dari Vapor tiap beberapa detik, tanpa perlu Vapor push ke
Python (Vapor di cloud publik tidak bisa reach Python di jaringan hotspot
lokal -- lihat docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md).

"Batch aktif" didefinisikan sebagai baris GET /api/batches dengan
selesaiPada == None (dikonfirmasi saat implementasi terhadap data asli
Vapor). Kalau ada lebih dari satu, dipilih yang mulaiPada paling baru.
Threshold-nya diambil lewat retailGrade.id yang match antara baris batch &
baris GET /api/aturan-threshold.

Kegagalan fetch (network/HTTP) TIDAK mereset cache ke default -- cache
dibiarkan seperti kondisi terakhir, cukup log warning (beda dengan "memang
tidak ada batch aktif", yang justru harus mereset cache).
"""

import asyncio
from typing import Optional

from app.integrations.vapor_client import fetch_batches, fetch_threshold_for_grade
from app.models.threshold_config import ThresholdConfig
from app.services import batch_state
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _find_active_batch(batches: list) -> Optional[dict]:
    """Batch dengan selesaiPada == None; kalau lebih dari satu, ambil mulaiPada paling baru."""
    active = [b for b in batches if b.get("selesaiPada") is None]
    if not active:
        return None
    return max(active, key=lambda b: b.get("mulaiPada") or "")


async def poll_once() -> None:
    """Satu siklus polling: fetch batches -> cari yang aktif -> update/reset cache."""
    batches = await fetch_batches()
    if batches is None:
        logger.warning("Gagal fetch /batches dari Vapor, cache batch dibiarkan seperti sebelumnya")
        return

    active_batch = _find_active_batch(batches)
    previous_batch_id = batch_state.get_active_batch_id()

    if active_batch is None:
        if previous_batch_id is not None:
            logger.info(
                "Tidak ada batch aktif di Vapor, reset cache (sebelumnya batch=%s)",
                previous_batch_id,
            )
        batch_state.deactivate_batch()
        return

    batch_id = active_batch["id"]
    retail_grade_id = (active_batch.get("retailGrade") or {}).get("id")
    if retail_grade_id is None:
        logger.warning("Batch aktif id=%s tidak punya retailGrade, lewati update cache", batch_id)
        return

    threshold_data = await fetch_threshold_for_grade(retail_grade_id)
    if threshold_data is None:
        logger.warning(
            "Gagal ambil threshold untuk retailGrade=%s (batch=%s), cache "
            "dibiarkan seperti sebelumnya",
            retail_grade_id, batch_id,
        )
        return

    threshold = ThresholdConfig.from_vapor_response(threshold_data)
    batch_state.activate_batch(batch_id, threshold)
    if previous_batch_id != batch_id:
        logger.info("Batch %s diaktifkan lewat polling (retailGrade=%s)", batch_id, retail_grade_id)


async def run_poller(interval_seconds: int) -> None:
    """
    Loop tak terbatas: poll_once() tiap interval_seconds detik, selama
    aplikasi hidup. Dibungkus try/except per-siklus supaya satu exception
    tak terduga tidak menjatuhkan seluruh task (spec: Error handling).
    Dijalankan sebagai asyncio.create_task() dari app/main.py lifespan,
    dibatalkan (task.cancel()) saat shutdown.
    """
    while True:
        try:
            await poll_once()
        except Exception:
            logger.exception("Poller gagal di satu siklus, lanjut ke siklus berikutnya")
        await asyncio.sleep(interval_seconds)
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `pytest tests/test_services/test_batch_poller.py -v`
Expected: PASS (all 7 tests)

- [ ] **Step 5: Commit**

```bash
git add app/services/batch_poller.py tests/test_services/test_batch_poller.py
git commit -m "feat: add background batch/threshold poller for Vapor sync"
```

---

### Task 8: Wire both background tasks into FastAPI lifespan

**Files:**
- Modify: `app/main.py`
- Create: `tests/test_main.py`

**Interfaces:**
- Consumes: `app.services.batch_poller.run_poller(interval_seconds)` (Task 7), `app.services.vapor_retry_queue.run_retry_worker(interval_seconds)` (Task 5), `settings.BATCH_POLL_INTERVAL_SECONDS` / `settings.VAPOR_RETRY_INTERVAL_SECONDS` (Task 3).
- Produces: `app.main.app` now started via a `lifespan` context manager that creates/cancels the two background tasks.

- [ ] **Step 1: Write the failing test**

Create `tests/test_main.py`:

```python
"""
Test untuk app.main lifespan -- pastikan background task (batch poller &
retry worker) start saat startup dan berhenti bersih saat shutdown, tanpa
melempar exception. run_poller/run_retry_worker di-mock jadi coroutine yang
langsung selesai, supaya test cepat dan tidak menunggu interval asli / hit
Vapor asli.
"""

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app


def test_app_starts_and_stops_background_tasks_cleanly():
    with patch("app.main.run_poller", new=AsyncMock(return_value=None)), \
         patch("app.main.run_retry_worker", new=AsyncMock(return_value=None)):
        with TestClient(app) as client:
            response = client.get("/health")
            assert response.status_code == 200
```

- [ ] **Step 2: Run the test to verify it fails**

Run: `pytest tests/test_main.py -v`
Expected: FAIL — `ModuleNotFoundError` or `AttributeError: <module 'app.main'> does not have the attribute 'run_poller'` (not imported yet)

- [ ] **Step 3: Add the lifespan context manager to `app/main.py`**

Replace the full contents of `app/main.py` with:

```python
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
```

- [ ] **Step 4: Run the test to verify it passes**

Run: `pytest tests/test_main.py -v`
Expected: PASS

- [ ] **Step 5: Run the full suite to confirm no regression**

Run: `pytest -v`
Expected: PASS (all tests, including all existing `tests/test_api/`, `tests/test_grading/`, `tests/test_vision/` files — bare `TestClient(app)` without `with` does not trigger lifespan events, so tests that don't use `with TestClient(app) as client:` are unaffected)

- [ ] **Step 6: Commit**

```bash
git add app/main.py tests/test_main.py
git commit -m "feat: start batch poller & Vapor retry worker via FastAPI lifespan"
```

---

### Task 9: Manual smoke test instructions (not automated)

**Files:** none — verification only, no code changes.

- [ ] **Step 1: Run the full automated test suite one final time**

Run: `pytest -v`
Expected: PASS (all tests across all files)

- [ ] **Step 2: Manually smoke-test against real Vapor (optional, only if the user wants to verify live)**

This step intentionally touches real production Vapor — only do this if the user explicitly asks to verify live behavior:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

In another terminal, confirm the poller picked up the currently active batch (if any) from real Vapor:

```bash
curl http://localhost:8000/batch/active
```

Watch the server logs for `"Batch %s diaktifkan lewat polling"` (only appears on a state transition, not every cycle) and for any `"Gagal fetch /batches dari Vapor"` warnings if the network/Vapor is unreachable.

To smoke-test the retry queue, temporarily set `VAPOR_API_URL=""` in `.env`, restart the server, POST a grading request through `/upload` (or call `process_grading` directly via a script), confirm a `"dimasukkan ke retry queue"` log line appears, then restore the real `VAPOR_API_URL` and restart — the retry worker should pick up and flush the queued item within `VAPOR_RETRY_INTERVAL_SECONDS`.

No commit needed for this task — it's a verification step only.
