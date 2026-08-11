"""
Segmentasi: memisahkan area jeruk dari background di foto.

Non-ML — pakai pendekatan classical CV: threshold di HSV (saturasi + value)
lalu ambil contour terbesar. Ide dasarnya: background netral (meja putih/
abu-abu) punya saturasi sangat rendah dibanding permukaan jeruk yang jenuh
warna, jadi threshold saturasi saja biasanya sudah cukup memisahkan objek.

KETERBATASAN YANG SUDAH DIUJI DAN PERLU DIKETAHUI:
Permukaan mengkilap/glossy (studio backdrop, meja mengkilap, dsb) bisa
memantulkan warna jeruk ke sekitarnya. Kalau pantulan itu punya GRADASI
HALUS ke permukaan jeruk asli (bukan tepi tegas), dia bisa ikut lolos
threshold dan tersambung ke mask utama -- dan secara topologi memang TIDAK
BISA dipisahkan dengan bersih pakai operasi morfologi (sudah dicoba: erode
bertingkat, morphological reconstruction -- semuanya tidak reliable untuk
kasus gradasi halus, karena tidak ada "leher tipis" yang jelas untuk
dipotong).

Solusi yang dipilih di sini BUKAN mencoba memperbaiki kasus itu secara
algoritmik (berisiko merusak kasus normal yang sudah bagus), tapi:
1. Tetap pakai pipeline yang simpel & terbukti solid untuk kondisi umum.
2. Sediakan calculate_solidity() untuk MENDETEKSI kalau hasil segmentasi
   mencurigakan (mask jauh dari bentuk cembung yang wajar untuk jeruk),
   supaya pemanggil (grading_service) bisa memilih menolak/minta foto
   ulang alih-alih diam-diam menghasilkan ukuran yang salah.

REKOMENDASI SETUP FISIK: pakai background MATTE (tidak mengkilap), idealnya
warna gelap/kontras jauh dari oranye (biru tua, hijau tua, atau hitam
matte). Ini menghilangkan akar masalah reflection sepenuhnya, jauh lebih
reliable daripada mencoba mengoreksinya lewat kode.
"""

import cv2
import numpy as np

SATURATION_MIN = 60
VALUE_MIN = 110
MORPH_KERNEL_SIZE = 15

# Solidity = luas contour MENTAH (sebelum convex hull) / luas convex
# hull-nya. Jeruk yang tersegmentasi bersih (bentuk cembung wajar)
# solidity-nya mendekati 1.0. Solidity yang jauh di bawah ini
# mengindikasikan ada tonjolan non-cembung yang "ditelan" convex hull --
# indikasi kuat reflection/shadow ikut ke-threshold.
SOLIDITY_WARNING_THRESHOLD = 0.95


def _raw_largest_contour(image: np.ndarray):
    """
    Internal: jalankan threshold + cleanup morfologi, kembalikan contour
    terbesar SEBELUM convex hull diterapkan. Dipakai bareng oleh
    segment_fruit() dan calculate_solidity() supaya logic threshold-nya
    cuma ada di satu tempat.

    Return None kalau tidak ada contour sama sekali.
    """
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    raw_mask = cv2.inRange(
        hsv,
        (0, SATURATION_MIN, VALUE_MIN),
        (179, 255, 255),
    )

    kernel = np.ones((MORPH_KERNEL_SIZE, MORPH_KERNEL_SIZE), np.uint8)
    cleaned = cv2.morphologyEx(raw_mask, cv2.MORPH_OPEN, kernel)
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    return max(contours, key=cv2.contourArea)


def segment_fruit(image: np.ndarray) -> np.ndarray:
    """
    Terima image (BGR, hasil cv2.imdecode/cv2.imread), kembalikan mask
    biner (255 = jeruk, 0 = background) sebesar frame asli.

    Mengembalikan mask kosong (semua nol) kalau tidak ada contour yang
    terdeteksi sama sekali.

    Catatan: fungsi ini TIDAK memvalidasi kualitas hasil segmentasi.
    Pemanggil yang peduli soal itu (misal grading_service) sebaiknya cek
    juga lewat calculate_solidity(image) -- lihat docstring modul ini.
    """
    contour = _raw_largest_contour(image)
    if contour is None:
        return np.zeros(image.shape[:2], dtype=np.uint8)

    # Jeruk secara bentuk itu cembung (convex), jadi convex hull aman
    # dipakai untuk menghaluskan tepi mask -- tapi lihat calculate_solidity()
    # soal kapan asumsi ini mulai tidak berlaku.
    hull = cv2.convexHull(contour)

    mask = np.zeros(image.shape[:2], dtype=np.uint8)
    cv2.drawContours(mask, [hull], -1, 255, thickness=cv2.FILLED)
    return mask


def get_fruit_contour(mask: np.ndarray):
    """
    Helper: ambil contour tunggal dari mask hasil segment_fruit().
    Return None kalau mask kosong (tidak ada jeruk terdeteksi).
    """
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    return max(contours, key=cv2.contourArea)


def calculate_solidity(image: np.ndarray) -> float:
    """
    Hitung solidity = luas contour MENTAH (sebelum convex hull) / luas
    convex hull-nya, dihitung ulang dari image asli (bukan dari mask hasil
    segment_fruit(), yang sudah di-hull dan karena itu solidity-nya akan
    selalu ~1.0 secara trivial -- tidak mengukur apa-apa).

    Return 1.0 kalau tidak ada contour sama sekali (kasus "tidak ada
    jeruk terdeteksi" itu masalah berbeda, cek lewat get_fruit_contour
    pada mask hasil segment_fruit()).
    """
    contour = _raw_largest_contour(image)
    if contour is None:
        return 1.0
    hull = cv2.convexHull(contour)
    hull_area = cv2.contourArea(hull)
    if hull_area == 0:
        return 1.0
    return cv2.contourArea(contour) / hull_area


def is_segmentation_reliable(image: np.ndarray) -> bool:
    """Shortcut: True kalau solidity di atas ambang batas yang wajar."""
    return calculate_solidity(image) >= SOLIDITY_WARNING_THRESHOLD


def debug_segmentation(image: np.ndarray, output_path: str) -> None:
    """
    Utility debug: jalankan segment_fruit() lalu simpan foto dengan mask
    di-overlay warna hijau + outline + info solidity, buat validasi
    visual cepat. Tidak dipakai di alur produksi.
    """
    mask = segment_fruit(image)
    contour = get_fruit_contour(mask)
    solidity = calculate_solidity(image)
    reliable = solidity >= SOLIDITY_WARNING_THRESHOLD

    overlay = image.copy()
    overlay[mask == 255] = (0, 255, 0)
    blended = cv2.addWeighted(image, 0.6, overlay, 0.4, 0)

    if contour is not None:
        color = (0, 0, 255) if reliable else (0, 140, 255)
        cv2.drawContours(blended, [contour], -1, color, 8)

    label = f"solidity={solidity:.3f}"
    if not reliable:
        label += " (WARNING: kemungkinan reflection/shadow ikut terbaca)"
    cv2.putText(
        blended, label, (30, 60),
        cv2.FONT_HERSHEY_SIMPLEX, 1.4,
        (0, 0, 255) if not reliable else (0, 150, 0),
        3, cv2.LINE_AA,
    )

    cv2.imwrite(output_path, blended)