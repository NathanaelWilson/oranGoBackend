"""
Script buat testing cepat modul app/vision/segmentation.py, tanpa perlu
jalanin API/FastAPI dulu.

Cara pakai:
    python scripts/test_segmentation.py
    python scripts/test_segmentation.py --image tests/sample_images/nama_foto.jpg

Kalau --image tidak diisi, otomatis pakai foto pertama yang ketemu di
tests/sample_images/.

WAJIB dijalankan dari root folder project (folder yang ada app/, tests/,
scripts/ di dalamnya), supaya import app.vision.segmentation berhasil.
"""

import argparse
import sys
from pathlib import Path

import cv2

# Supaya "from app.vision.segmentation import ..." ketemu walau script ini
# dijalankan dari mana saja, asal masih di dalam project.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.vision.segmentation import (
    segment_fruit,
    get_fruit_contour,
    calculate_solidity,
    SOLIDITY_WARNING_THRESHOLD,
    debug_segmentation,
)


def find_default_image(sample_dir: Path) -> Path:
    exts = {".jpg", ".jpeg", ".png"}
    candidates = sorted(p for p in sample_dir.iterdir() if p.suffix.lower() in exts)
    if not candidates:
        raise FileNotFoundError(
            f"Tidak ada foto (.jpg/.jpeg/.png) di {sample_dir}. "
            "Taruh foto jeruk di situ dulu, atau pakai --image."
        )
    return candidates[0]


def main():
    parser = argparse.ArgumentParser(description="Test cepat modul segmentasi jeruk")
    parser.add_argument(
        "--image",
        type=str,
        default=None,
        help="Path ke foto yang mau ditest (default: foto pertama di tests/sample_images/)",
    )
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent
    sample_dir = project_root / "tests" / "sample_images"

    image_path = Path(args.image) if args.image else find_default_image(sample_dir)
    if not image_path.exists():
        raise FileNotFoundError(f"Foto tidak ditemukan: {image_path}")

    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError(f"Gagal baca foto (format tidak didukung?): {image_path}")

    mask = segment_fruit(image)
    contour = get_fruit_contour(mask)

    if contour is None:
        print("GAGAL: tidak ada jeruk terdeteksi di foto ini.")
        print("Coba cek pencahayaan/background foto, atau sesuaikan SATURATION_MIN")
        print("dan VALUE_MIN di app/vision/segmentation.py")
        return

    x, y, w, h = cv2.boundingRect(contour)
    solidity = calculate_solidity(image)
    print(f"Foto           : {image_path}")
    print(f"Ukuran foto    : {image.shape[1]}x{image.shape[0]}px")
    print(f"Bounding box   : {w}x{h}px (rasio tinggi/lebar = {h / w:.3f})")
    print("  -> idealnya mendekati 1.0 kalau jeruk bulat & terpotret tegak lurus")
    print(f"Solidity       : {solidity:.4f} (ambang batas: {SOLIDITY_WARNING_THRESHOLD})")
    if solidity < SOLIDITY_WARNING_THRESHOLD:
        print("  -> WARNING: kemungkinan ada reflection/shadow yang ikut ke-threshold.")
        print("     Cek background foto (idealnya matte, tidak mengkilap) atau foto ulang.")

    output_dir = sample_dir / "_debug_output"
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / f"{image_path.stem}_debug.png"
    debug_segmentation(image, str(output_path))

    print(f"\nHasil overlay disimpan di: {output_path}")
    print("Buka file itu untuk cek visual apakah mask sudah pas menutupi jeruk.")


if __name__ == "__main__":
    main()