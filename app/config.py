"""
Konfigurasi terpusat aplikasi.

Semua nilai yang bisa berubah antar-environment (URL Vapor, kalibrasi kamera,
bobot grading default, dll) sebaiknya dibaca dari sini, bukan di-hardcode
di dalam modul lain.

Nilai-nilai sensitif (API key, URL) diambil dari environment variable
(lihat .env.example) supaya tidak ke-commit ke git.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    # --- Server ---
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))

    # --- Vapor (jembatan ke DB, juga yang serve dashboard iPad) ---
    VAPOR_API_URL: str = os.getenv("VAPOR_API_URL", "http://localhost:8080/api")
    VAPOR_API_KEY: str = os.getenv("VAPOR_API_KEY", "")

    # --- Interval polling batch/threshold & retry kirim ke Vapor (detik) ---
    # ~7-10 detik, mendekati rata-rata satu siklus grading (lihat
    # docs/superpowers/specs/2026-08-18-vapor-batch-sync-design.md).
    BATCH_POLL_INTERVAL_SECONDS: int = int(os.getenv("BATCH_POLL_INTERVAL_SECONDS", "8"))
    VAPOR_RETRY_INTERVAL_SECONDS: int = int(os.getenv("VAPOR_RETRY_INTERVAL_SECONDS", "8"))

    # --- ESP32-C6 feedback (opsional, kirim grade untuk nyalain LED indikator) ---
    ESP_CALLBACK_ENABLED: bool = os.getenv("ESP_CALLBACK_ENABLED", "false").lower() == "true"
    # Contoh: http://172.20.10.5 (tanpa trailing slash, tanpa path /set-grade)
    ESP_C6_URL: str = os.getenv("ESP_C6_URL", "")

    # --- Device default ---
    # ESP32-CAM sekarang cuma kirim foto+berat (lihat POST /upload), tidak
    # ada device_id di payload-nya -- jadi device_id di-set di sini.
    DEFAULT_DEVICE_ID: str = os.getenv("DEFAULT_DEVICE_ID", "esp32cam-01")

    # --- Kalibrasi kamera (px ke cm) ---
    # TODO: sesuaikan dengan hasil scripts/calibrate_camera.py
    PX_PER_CM: float = float(os.getenv("CAMERA_CALIBRATION_PX_PER_CM", "38.5"))

    # --- Penyimpanan foto mentah (opsional, untuk audit/debug) ---
    SAVE_RAW_IMAGES: bool = os.getenv("SAVE_RAW_IMAGES", "true").lower() == "true"
    RAW_IMAGE_DIR: str = os.getenv("RAW_IMAGE_DIR", "data/raw_images")


settings = Settings()
