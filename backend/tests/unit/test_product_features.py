from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageEnhance

from app.catalog.fixtures import CATALOG_FIXTURES
from app.imaging.product_features import compute_product_features, cosine_similarity

_FIXTURES_BY_SKU = {f.sku: f for f in CATALOG_FIXTURES}


def _features_for(sku: str):
    return compute_product_features(_FIXTURES_BY_SKU[sku].image_generator())


def test_feature_vector_has_expected_dimensions_and_range():
    features = _features_for("DEMO-SHOE-001")
    assert len(features) == 48
    assert all(isinstance(v, float) for v in features)


def test_identical_image_has_similarity_one():
    image = _FIXTURES_BY_SKU["DEMO-SHOE-001"].image_generator()
    f1 = compute_product_features(image)
    f2 = compute_product_features(image)
    assert cosine_similarity(f1, f2) == 1.0


def test_tolerant_to_minor_crop():
    original = _FIXTURES_BY_SKU["DEMO-SHOE-001"].image_generator()
    w, h = original.size
    cropped = original.crop((int(w * 0.05), int(h * 0.05), int(w * 0.95), int(h * 0.95))).resize((w, h))

    similarity = cosine_similarity(compute_product_features(original), compute_product_features(cropped))
    assert similarity > 0.98


def test_tolerant_to_brightness_shift():
    original = _FIXTURES_BY_SKU["DEMO-SHOE-001"].image_generator()
    brighter = ImageEnhance.Brightness(original).enhance(1.3)
    darker = ImageEnhance.Brightness(original).enhance(0.7)
    orig_feat = compute_product_features(original)

    assert cosine_similarity(orig_feat, compute_product_features(brighter)) > 0.98
    assert cosine_similarity(orig_feat, compute_product_features(darker)) > 0.98


def test_tolerant_to_jpeg_recompression():
    original = _FIXTURES_BY_SKU["DEMO-SHOE-001"].image_generator()
    buf = BytesIO()
    original.save(buf, format="JPEG", quality=30)
    recompressed = Image.open(buf)

    similarity = cosine_similarity(
        compute_product_features(original), compute_product_features(recompressed)
    )
    assert similarity > 0.98


def test_discriminates_between_different_demo_products():
    """The five demo catalog products are visually distinct enough that no
    pair should be confusable as a MATCH under the configured threshold
    (0.90) -- this is what makes the signal meaningfully able to say
    'mismatch' at all. Not a claim that this generalizes to real product
    photography; see the module docstring."""
    skus = list(_FIXTURES_BY_SKU.keys())
    feats = {sku: _features_for(sku) for sku in skus}

    for i, sku_a in enumerate(skus):
        for sku_b in skus[i + 1 :]:
            similarity = cosine_similarity(feats[sku_a], feats[sku_b])
            assert similarity < 0.90, f"{sku_a} vs {sku_b} too similar: {similarity}"


def test_not_robust_to_full_frame_rotation():
    """Documented limitation, verified rather than assumed: a whole-frame
    90-degree rotation measurably reduces similarity below the MATCH
    threshold for this baseline. This test exists so the limitation is
    caught by CI if someone silently "fixes" the feature method without
    updating the documented caveats."""
    original = _FIXTURES_BY_SKU["DEMO-SHOE-001"].image_generator()
    w, h = original.size
    rotated = original.rotate(90, expand=True).resize((w, h))

    similarity = cosine_similarity(compute_product_features(original), compute_product_features(rotated))
    assert similarity < 0.90
