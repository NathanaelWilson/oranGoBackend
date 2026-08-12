"""
Unit test untuk app.vision.color_analyzer — pakai foto contoh di
tests/sample_images/.
"""

import os
import cv2
import pytest

from app.vision.segmentation import segment_fruit
from app.vision.color_analyzer import calculate_orange_percentage

SAMPLE_IMAGE = os.path.join(
    os.path.dirname(__file__), "..", "sample_images", "jeruk_1.jpeg"
)


@pytest.fixture
def sample_image():
    image = cv2.imread(SAMPLE_IMAGE)
    assert image is not None, f"Gagal load sample image: {SAMPLE_IMAGE}"
    return image


def test_calculate_orange_percentage_in_valid_range(sample_image):
    mask = segment_fruit(sample_image)
    pct = calculate_orange_percentage(sample_image, mask)
    assert 0.0 <= pct <= 100.0


def test_calculate_orange_percentage_empty_mask_returns_zero(sample_image):
    empty_mask = cv2.bitwise_not(sample_image[:, :, 0]) * 0  # mask semua nol
    pct = calculate_orange_percentage(sample_image, empty_mask)
    assert pct == 0.0
