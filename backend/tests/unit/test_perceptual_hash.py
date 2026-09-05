from __future__ import annotations

from io import BytesIO

from PIL import Image

from app.imaging.perceptual_hash import compute_phash, hamming_distance
from tests.conftest import make_structured_image

HASH_SIZE = 8
TOTAL_BITS = HASH_SIZE * HASH_SIZE


def test_identical_image_has_zero_distance():
    image = make_structured_image("a")
    hash_1 = compute_phash(image, hash_size=HASH_SIZE)
    hash_2 = compute_phash(image, hash_size=HASH_SIZE)
    assert hash_1 == hash_2
    assert hamming_distance(hash_1, hash_2) == 0


def test_hash_is_a_fixed_length_hex_string():
    image = make_structured_image("a")
    result = compute_phash(image, hash_size=HASH_SIZE)
    assert len(result) == TOTAL_BITS // 4  # 64 bits -> 16 hex chars
    int(result, 16)  # must be valid hex


def test_resized_duplicate_is_very_close():
    original = make_structured_image("a", size=(640, 480))
    upscaled = original.resize((1600, 1200), Image.LANCZOS)
    downscaled = original.resize((160, 120), Image.LANCZOS)

    original_hash = compute_phash(original, hash_size=HASH_SIZE)
    up_hash = compute_phash(upscaled, hash_size=HASH_SIZE)
    down_hash = compute_phash(downscaled, hash_size=HASH_SIZE)

    assert hamming_distance(original_hash, up_hash) <= 5
    assert hamming_distance(original_hash, down_hash) <= 5


def test_recompressed_duplicate_is_very_close():
    original = make_structured_image("a", size=(640, 480))

    buf_high = BytesIO()
    original.save(buf_high, format="JPEG", quality=95)
    high_quality = Image.open(buf_high)

    buf_low = BytesIO()
    original.save(buf_low, format="JPEG", quality=30)
    low_quality = Image.open(buf_low)

    original_hash = compute_phash(original, hash_size=HASH_SIZE)
    high_hash = compute_phash(high_quality, hash_size=HASH_SIZE)
    low_hash = compute_phash(low_quality, hash_size=HASH_SIZE)

    assert hamming_distance(original_hash, high_hash) <= 5
    assert hamming_distance(original_hash, low_hash) <= 5


def test_clearly_different_image_has_large_distance():
    image_a = make_structured_image("a")
    image_b = make_structured_image("b")

    hash_a = compute_phash(image_a, hash_size=HASH_SIZE)
    hash_b = compute_phash(image_b, hash_size=HASH_SIZE)

    distance = hamming_distance(hash_a, hash_b)
    # Comfortably beyond both the HIGH_SIMILARITY and POSSIBLE_REUSE
    # thresholds (5 and 12 respectively) -- these are genuinely different
    # images and the hash must reflect that.
    assert distance > 12


def test_distance_ordering_is_sane():
    """distance(a, a) < distance(a, recompressed-a) < distance(a, b)."""
    image_a = make_structured_image("a")
    image_b = make_structured_image("b")

    buf = BytesIO()
    image_a.save(buf, format="JPEG", quality=25)
    recompressed_a = Image.open(buf)

    hash_a = compute_phash(image_a, hash_size=HASH_SIZE)
    hash_a2 = compute_phash(image_a, hash_size=HASH_SIZE)
    hash_recompressed = compute_phash(recompressed_a, hash_size=HASH_SIZE)
    hash_b = compute_phash(image_b, hash_size=HASH_SIZE)

    d_self = hamming_distance(hash_a, hash_a2)
    d_recompressed = hamming_distance(hash_a, hash_recompressed)
    d_different = hamming_distance(hash_a, hash_b)

    assert d_self == 0
    assert d_self <= d_recompressed <= d_different
    assert d_recompressed < d_different
