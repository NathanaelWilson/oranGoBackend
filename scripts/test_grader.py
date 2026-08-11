"""
Script test end-to-end: segmentation -> color -> size -> dummy weight ->
grading. Berguna buat lihat hasil akhir tanpa perlu jalanin API/ESP32
dulu.

Cara pakai (dari root folder project):
    python scripts/test_grader.py --image tests/sample_images/jeruk_1.jpeg --px-per-cm 264.9857

Kalau --px-per-cm tidak diisi, pakai default dari .env/config
(CAMERA_CALIBRATION_PX_PER_CM) -- lihat scripts/calibrate_camera.py untuk
dapat angka kalibrasi yang sebenarnya.

Berat jeruk MASIH DUMMY (random dari 5 kelas), belum dari load cell asli
-- jalankan beberapa kali buat lihat variasi grade yang keluar.
"""

import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.vision.segmentation import segment_fruit, calculate_solidity, SOLIDITY_WARNING_THRESHOLD
from app.vision.color_analyzer import calculate_orange_percentage
from app.vision.size_estimator import estimate_diameter_cm
from app.grading.grader import grade_fruit
from app.utils.dummy_weight import get_dummy_weight_with_class


def main():
    parser = argparse.ArgumentParser(description="Test end-to-end grading (pakai dummy weight)")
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
        print(f"WARNING: solidity segmentasi rendah ({solidity:.3f}) -- hasil grading")
        print("di bawah ini kemungkinan tidak akurat (cek dulu pakai test_segmentation.py).\n")

    mask = segment_fruit(image)
    px_per_cm = args.px_per_cm if args.px_per_cm is not None else settings.PX_PER_CM

    diameter_cm = estimate_diameter_cm(mask, px_per_cm)
    orange_pct = calculate_orange_percentage(image, mask)
    weight_class, weight_grams = get_dummy_weight_with_class()

    print(f"Foto              : {image_path}")
    print(f"Diameter          : {diameter_cm:.2f} cm")
    print(f"Persentase orange : {orange_pct:.2f}%")
    print(f"Berat (DUMMY)     : {weight_grams} gram (kelas acak: {weight_class})")

    result = grade_fruit(diameter_cm, orange_pct, weight_grams)

    print(f"\n=== HASIL GRADING ===")
    print(f"Score : {result['score']}")
    print(f"Grade : {result['grade']}")


if __name__ == "__main__":
    main()