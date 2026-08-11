"""
Script buat testing cepat app/vision/color_analyzer.py.

Cara pakai (dari root folder project):
    python scripts/test_color_analyzer.py
    python scripts/test_color_analyzer.py --image tests/sample_images/nama_foto.jpg

Kalau --image tidak diisi, otomatis pakai foto pertama yang ketemu di
tests/sample_images/.
"""

import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.vision.segmentation import segment_fruit
from app.vision.color_analyzer import calculate_orange_percentage, debug_color_analysis


def find_default_image(sample_dir: Path) -> Path:
    exts = {".jpg", ".jpeg", ".png"}
    candidates = sorted(p for p in sample_dir.iterdir() if p.suffix.lower() in exts)
    if not candidates:
        raise FileNotFoundError(f"Tidak ada foto di {sample_dir}")
    return candidates[0]


def main():
    parser = argparse.ArgumentParser(description="Test cepat modul color_analyzer")
    parser.add_argument("--image", type=str, default=None)
    args = parser.parse_args()

    project_root = Path(__file__).resolve().parent.parent
    sample_dir = project_root / "tests" / "sample_images"

    image_path = Path(args.image) if args.image else find_default_image(sample_dir)
    if not image_path.exists():
        raise FileNotFoundError(f"Foto tidak ditemukan: {image_path}")

    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError(f"Gagal baca foto: {image_path}")

    mask = segment_fruit(image)
    if not mask.any():
        print("GAGAL: segment_fruit tidak menemukan jeruk di foto ini.")
        return

    percentage = calculate_orange_percentage(image, mask)
    print(f"Foto                : {image_path}")
    print(f"Persentase orange   : {percentage:.2f}%")

    output_dir = sample_dir / "_debug_output"
    output_dir.mkdir(exist_ok=True)
    output_path = output_dir / f"{image_path.stem}_color_debug.png"
    debug_color_analysis(image, mask, str(output_path))
    print(f"\nHasil overlay (biru = area TIDAK terhitung orange) disimpan di:")
    print(f"  {output_path}")


if __name__ == "__main__":
    main()