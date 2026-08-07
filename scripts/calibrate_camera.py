"""
Script manual untuk kalibrasi kamera: menentukan rasio pixel-ke-cm
dengan cara memfoto objek referensi yang ukurannya sudah diketahui
(misal koin atau kertas ukuran standar) pada jarak/posisi yang sama
dengan setup kamera produksi.

Cara pakai (setelah diimplementasikan):
    python scripts/calibrate_camera.py --image path/ke/foto_referensi.jpg --known-diameter-cm 2.5

Hasilnya bisa dipakai buat isi CAMERA_CALIBRATION_PX_PER_CM di .env
"""

# TODO: implementasi setelah app.vision.calibration selesai
