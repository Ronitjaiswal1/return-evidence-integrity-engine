from __future__ import annotations

from PIL import Image

from app.config import Settings
from app.imaging.preprocessing import preprocess_image


def test_preprocess_converts_to_rgb_and_grayscale_array():
    settings = Settings(preprocess_max_dimension_px=2048)
    img = Image.new("CMYK", (100, 80))
    result = preprocess_image(img, settings)
    assert result.rgb_image.mode == "RGB"
    assert result.grayscale_array.shape == (80, 100)  # (height, width)


def test_preprocess_downscales_large_images():
    settings = Settings(preprocess_max_dimension_px=100)
    img = Image.new("RGB", (1000, 500))
    result = preprocess_image(img, settings)
    assert max(result.processed_width, result.processed_height) <= 100
    # Aspect ratio preserved (2:1)
    assert abs(result.processed_width / result.processed_height - 2.0) < 0.05


def test_preprocess_leaves_small_images_unchanged():
    settings = Settings(preprocess_max_dimension_px=2048)
    img = Image.new("RGB", (300, 200))
    result = preprocess_image(img, settings)
    assert result.processed_width == 300
    assert result.processed_height == 200
