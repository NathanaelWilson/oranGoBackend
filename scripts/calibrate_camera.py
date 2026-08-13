"""
Script kalibrasi kamera: hitung PX_PER_CM dari satu foto objek yang
diameter ASLI-nya sudah kamu ukur manual (pakai penggaris/jangka sorong).

Cara pakai (dari root folder project):
    python scripts/calibrate_camera.py --image tests/sample_images/jeruk_1.jpeg --known-diameter-cm 7.2

Foto yang dipakai idealnya diambil di POSISI KAMERA YANG SAMA dengan
setup produksi (jarak & sudut sama), supaya rasio yang dihasilkan valid
untuk foto-foto berikutnya.

PENTING: script ini menjalankan preprocess_image() (resize ke
STANDARD_SIZE + denoise + koreksi cahaya) dan diameter_px dengan metode
yang SAMA PERSIS dengan app.services.grading_service.process_grading()
(produksi) -- resolusi & metode ukur beda antara kalibrasi dan produksi
bikin PX_PER_CM yang dihasilkan tidak valid (ditemukan 2026-08-13, lihat
diskusi kalibrasi di Obsidian).

Hasilnya tinggal disalin ke CAMERA_CALIBRATION_PX_PER_CM di .env.
"""

import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.vision.preprocessing import preprocess_image
from app.vision.segmentation import segment_fruit, calculate_solidity, SOLIDITY_WARNING_THRESHOLD
from app.vision.measurements import calculate_diameter_px
from app.vision.calibration import calibrate_px_per_cm


def main():
    parser = argparse.ArgumentParser(description="Kalibrasi PX_PER_CM dari satu foto")
    parser.add_argument("--image", type=str, required=True, help="Path foto objek kalibrasi")
    parser.add_argument(
        "--known-diameter-cm",
        type=float,
        required=True,
        help="Diameter ASLI objek di foto ini, hasil ukur manual (cm)",
    )
    args = parser.parse_args()

    image_path = Path(args.image)
    if not image_path.exists():
        raise FileNotFoundError(f"Foto tidak ditemukan: {image_path}")

    raw_image = cv2.imread(str(image_path))
    if raw_image is None:
        raise ValueError(f"Gagal baca foto: {image_path}")

    # WAJIB: resize + preprocessing sama persis dengan yang dijalankan
    # grading_service.process_grading() sebelum segmentasi -- kalau
    # dilewatkan, PX_PER_CM yang dihasilkan cuma valid untuk resolusi foto
    # mentah, bukan untuk foto yang benar-benar diproses saat grading.
    image = preprocess_image(raw_image)

    solidity = calculate_solidity(image)
    if solidity < SOLIDITY_WARNING_THRESHOLD:
        print(f"WARNING: solidity segmentasi rendah ({solidity:.3f}).")
        print("Hasil kalibrasi ini mungkin tidak akurat -- cek dulu pakai")
        print("scripts/test_segmentation.py sebelum lanjut kalibrasi.\n")

    mask = segment_fruit(image)
    diameter_px = calculate_diameter_px(mask)
    px_per_cm = calibrate_px_per_cm(mask, args.known_diameter_cm)

    print(f"Foto                 : {image_path}")
    print(f"Ukuran asli foto     : {raw_image.shape[1]}x{raw_image.shape[0]}px")
    print(f"Ukuran setelah resize: {image.shape[1]}x{image.shape[0]}px (samain dgn produksi)")
    print(f"Diameter asli (input): {args.known_diameter_cm} cm")
    print(f"Diameter di foto     : {diameter_px:.1f} px")
    print(f"\n=> PX_PER_CM = {px_per_cm:.4f}")
    print(f"\nSalin nilai ini ke .env:")
    print(f"CAMERA_CALIBRATION_PX_PER_CM={px_per_cm:.4f}")


if __name__ == "__main__":
    main()