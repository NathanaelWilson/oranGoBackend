"""
Script buat testing cepat app/vision/size_estimator.py.

Cara pakai (dari root folder project):
    python scripts/test_size_estimator.py --image tests/sample_images/jeruk_1.jpeg --px-per-cm 256.4

Kalau --px-per-cm tidak diisi, otomatis pakai CAMERA_CALIBRATION_PX_PER_CM
dari .env / app.config (kalau ada).
"""

import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.vision.segmentation import segment_fruit, calculate_solidity, SOLIDITY_WARNING_THRESHOLD
from app.vision.size_estimator import calculate_diameter_px, estimate_diameter_cm


def main():
    parser = argparse.ArgumentParser(description="Test cepat modul size_estimator")
    parser.add_argument("--image", type=str, required=True)
    parser.add_argument(
        "--px-per-cm",
        type=float,
        default=None,
        help="Rasio kalibrasi. Default: ambil dari .env (CAMERA_CALIBRATION_PX_PER_CM)",
    )
    args = parser.parse_args()

    image_path = Path(args.image)
    if not image_path.exists():
        raise FileNotFoundError(f"Foto tidak ditemukan: {image_path}")

    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError(f"Gagal baca foto: {image_path}")

    solidity = calculate_solidity(image)
    if solidity < SOLIDITY_WARNING_THRESHOLD:
        print(f"WARNING: solidity segmentasi rendah ({solidity:.3f}) -- hasil di bawah")
        print("ini mungkin tidak akurat. Cek dulu pakai test_segmentation.py.\n")

    mask = segment_fruit(image)
    diameter_px = calculate_diameter_px(mask)

    px_per_cm = args.px_per_cm if args.px_per_cm is not None else settings.PX_PER_CM

    print(f"Foto           : {image_path}")
    print(f"Diameter (px)  : {diameter_px:.1f}")
    print(f"PX_PER_CM dipakai: {px_per_cm} {'(dari --px-per-cm)' if args.px_per_cm else '(dari .env/default)'}")

    diameter_cm = estimate_diameter_cm(mask, px_per_cm)
    print(f"\n=> Diameter estimasi: {diameter_cm:.2f} cm")


if __name__ == "__main__":
    main()