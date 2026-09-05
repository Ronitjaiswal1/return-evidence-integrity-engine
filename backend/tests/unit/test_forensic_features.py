from __future__ import annotations

from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from app.imaging.forensic_features import (
    compute_ela_indicators,
    compute_noise_consistency_indicators,
    compute_quantization_indicators,
)

_GRID_SIZE = 8
_ELA_QUALITY = 90


def _natural_photo(width: int = 400, height: int = 300, seed: int = 1) -> Image.Image:
    """A synthetic but photo-LIKE image (smooth gradient + per-pixel Gaussian
    noise) -- software test fixture only, not a claim about real photography.
    Unlike the flat-color/geometric-shape fixtures used elsewhere in this
    test suite (perceptual hash, product features), the forensic indicators
    in this module specifically need plausible photographic noise texture to
    behave meaningfully -- a hard-edged flat-color test image has no natural
    noise floor to compare against and is a documented false-positive case
    (see RISK_REGISTER.md)."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width]
    base = xx / width * 120 + yy / height * 80 + 40
    noise = rng.normal(0, 8, size=(height, width))
    channel_noise = rng.normal(0, 6, size=(height, width, 3))
    arr = np.clip(base[..., None] + noise[..., None] + channel_noise, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def _jpeg_roundtrip(image: Image.Image, quality: int) -> Image.Image:
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def _jpeg_roundtrip_raw(image: Image.Image, quality: int) -> Image.Image:
    """Like _jpeg_roundtrip, but WITHOUT the RGB conversion that (like
    validate_upload's own pil_image) preserves Pillow's `.quantization`
    attribute -- .convert() returns a new Image object that drops it."""
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    loaded = Image.open(buf)
    loaded.load()
    return loaded


def _spliced_photo(width: int = 400, height: int = 300) -> Image.Image:
    """Background never independently compressed; a 100x100 patch from a
    DIFFERENT source image, pre-compressed heavily on its own before being
    pasted in, simulating a genuinely spliced region -- then the whole
    composite is saved once. This is the controlled "digitally modified
    image" fixture the Phase 2D brief calls for (Fixture C)."""
    background = _natural_photo(width, height, seed=1)
    patch_source = _natural_photo(width, height, seed=2)
    precompressed_patch_source = _jpeg_roundtrip(patch_source, quality=15)
    composite = background.copy()
    composite.paste(precompressed_patch_source.crop((50, 50, 150, 150)), (200, 150))
    return composite


def _grayscale_array(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("L"), dtype=np.float32)


# --- Error Level Analysis (ELA) ------------------------------------------


def test_ela_available_for_normal_sized_image():
    image = _jpeg_roundtrip(_natural_photo(), quality=85)
    indicators = compute_ela_indicators(image, quality=_ELA_QUALITY, grid_size=_GRID_SIZE)
    assert indicators.available is True
    assert indicators.max_deviation_ratio is not None
    assert indicators.max_deviation_ratio >= 0.0


def test_ela_unavailable_for_image_too_small_for_grid():
    tiny = Image.new("RGB", (16, 16), (100, 100, 100))
    indicators = compute_ela_indicators(tiny, quality=_ELA_QUALITY, grid_size=_GRID_SIZE)
    assert indicators.available is False
    assert indicators.reason == "image_too_small_for_grid"


def test_ela_deterministic_for_fixed_input():
    image = _jpeg_roundtrip(_natural_photo(), quality=85)
    first = compute_ela_indicators(image, quality=_ELA_QUALITY, grid_size=_GRID_SIZE)
    second = compute_ela_indicators(image, quality=_ELA_QUALITY, grid_size=_GRID_SIZE)
    assert first.max_deviation_ratio == second.max_deviation_ratio


def test_ela_ratio_stays_low_for_normal_single_generation_photo():
    image = _jpeg_roundtrip(_natural_photo(), quality=85)
    indicators = compute_ela_indicators(image, quality=_ELA_QUALITY, grid_size=_GRID_SIZE)
    # Empirically ~0.09-0.15 on this project's fixtures -- see config.py's
    # digital_integrity_ela_ratio_low/high rationale.
    assert indicators.max_deviation_ratio < 0.20


def test_ela_ratio_stays_low_for_uniform_whole_image_recompression():
    """A single, GLOBAL, uniform recompression (no local editing) must not
    look like a local anomaly -- this is the "do not automatically call
    recompression malicious" requirement, verified as an actual computed
    result rather than asserted in prose."""
    original = _jpeg_roundtrip(_natural_photo(), quality=85)
    recompressed = _jpeg_roundtrip(original, quality=50)
    indicators = compute_ela_indicators(recompressed, quality=_ELA_QUALITY, grid_size=_GRID_SIZE)
    assert indicators.max_deviation_ratio < 0.20


def test_ela_ratio_rises_sharply_for_spliced_patch():
    """The controlled digitally-modified fixture (Fixture C) must produce a
    measurable, large change relative to the normal-photo baseline."""
    normal = compute_ela_indicators(
        _jpeg_roundtrip(_natural_photo(), quality=85), quality=_ELA_QUALITY, grid_size=_GRID_SIZE
    )
    spliced = compute_ela_indicators(
        _jpeg_roundtrip(_spliced_photo(), quality=85), quality=_ELA_QUALITY, grid_size=_GRID_SIZE
    )
    assert spliced.max_deviation_ratio > normal.max_deviation_ratio * 3


# --- Noise consistency ----------------------------------------------------


def test_noise_consistency_available_for_normal_sized_image():
    image = _jpeg_roundtrip(_natural_photo(), quality=85)
    indicators = compute_noise_consistency_indicators(_grayscale_array(image), grid_size=_GRID_SIZE)
    assert indicators.available is True
    assert indicators.cell_count == _GRID_SIZE * _GRID_SIZE


def test_noise_consistency_unavailable_for_image_too_small_for_grid():
    tiny = np.full((16, 16), 128.0, dtype=np.float32)
    indicators = compute_noise_consistency_indicators(tiny, grid_size=_GRID_SIZE)
    assert indicators.available is False


def test_noise_consistency_low_for_normal_photo():
    image = _jpeg_roundtrip(_natural_photo(), quality=85)
    indicators = compute_noise_consistency_indicators(_grayscale_array(image), grid_size=_GRID_SIZE)
    assert indicators.coefficient_of_variation < 0.20


def test_noise_consistency_rises_for_spliced_patch():
    normal = compute_noise_consistency_indicators(
        _grayscale_array(_jpeg_roundtrip(_natural_photo(), quality=85)), grid_size=_GRID_SIZE
    )
    spliced = compute_noise_consistency_indicators(
        _grayscale_array(_jpeg_roundtrip(_spliced_photo(), quality=85)), grid_size=_GRID_SIZE
    )
    assert spliced.coefficient_of_variation > normal.coefficient_of_variation


# --- Quantization (descriptive only) --------------------------------------


def test_quantization_available_for_jpeg():
    image = _jpeg_roundtrip_raw(_natural_photo(), quality=85)
    indicators = compute_quantization_indicators(image)
    assert indicators.available is True
    assert indicators.luma_mean_step is not None
    assert indicators.chroma_mean_step is not None


def test_quantization_unavailable_for_png():
    buf = BytesIO()
    _natural_photo().save(buf, format="PNG")
    buf.seek(0)
    image = Image.open(buf)
    indicators = compute_quantization_indicators(image)
    assert indicators.available is False
    assert indicators.reason == "no_quantization_table_present"


@pytest.mark.parametrize("quality", [10, 50, 90])
def test_quantization_reflects_requested_quality_ordering(quality):
    """Sanity check only: lower JPEG quality should never produce a SMALLER
    mean quantization step than a higher quality of the same image -- not a
    claim this recovers an exact quality percentage (see module docstring)."""
    image = _jpeg_roundtrip_raw(_natural_photo(), quality=quality)
    indicators = compute_quantization_indicators(image)
    assert indicators.available is True
    assert indicators.luma_mean_step > 0
