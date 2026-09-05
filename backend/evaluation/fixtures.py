"""
Deterministic evidence-image rendering for evaluation cases -- Phase 2E-A.

Every function here is a pure function of its documented inputs (an explicit
numpy seed for anything with pixel noise, an explicit JPEG quality, an
explicit SKU) -- calling it twice with the same arguments always produces
byte-identical output. This is what makes the evaluation dataset
reproducible: `evaluation/dataset.py` never stores raw image files, only the
small set of parameters (`schema.EvidenceFixtureSpec`) needed to regenerate
them exactly.

The "natural photo" / "spliced photo" generators are the same technique
already established and empirically calibrated in Phase 2D's own test suite
(`tests/unit/test_forensic_features.py`) -- reimplemented here as reusable,
non-test-only code rather than imported from the test tree, since evaluation
tooling should not depend on the test suite.
"""
from __future__ import annotations

from io import BytesIO
from typing import Callable

import numpy as np
from PIL import Image

from evaluation.schema import EvidenceFixtureSpec, FixtureKind

from app.catalog.fixtures import CATALOG_FIXTURES

_CATALOG_BY_SKU = {fixture.sku: fixture for fixture in CATALOG_FIXTURES}


def _natural_photo(width: int, height: int, seed: int) -> Image.Image:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width]
    base = xx / width * 120 + yy / height * 80 + 40
    noise = rng.normal(0, 8, size=(height, width))
    channel_noise = rng.normal(0, 6, size=(height, width, 3))
    arr = np.clip(base[..., None] + noise[..., None] + channel_noise, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def _encode_jpeg(image: Image.Image, quality: int) -> bytes:
    buf = BytesIO()
    image.convert("RGB").save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def _decode(data: bytes) -> Image.Image:
    return Image.open(BytesIO(data)).convert("RGB")


def natural_photo_bytes(seed: int, quality: int = 85, width: int = 400, height: int = 300) -> bytes:
    return _encode_jpeg(_natural_photo(width, height, seed), quality)


def spliced_photo_bytes(
    seed: int, patch_seed: int, quality: int = 85, width: int = 400, height: int = 300
) -> bytes:
    """A controlled splice: a patch from a DIFFERENT source image,
    pre-compressed heavily on its own, pasted into a never-independently
    -compressed background, then the whole composite saved once. See
    app.imaging.forensic_features's module docstring for why this is the
    genuine, explainable scenario Error-Level-Analysis is designed to catch."""
    background = _natural_photo(width, height, seed)
    patch_source = _natural_photo(width, height, patch_seed)
    precompressed_patch = _decode(_encode_jpeg(patch_source, quality=15))
    composite = background.copy()
    composite.paste(precompressed_patch.crop((50, 50, 150, 150)), (200, 150))
    return _encode_jpeg(composite, quality)


def tiny_image_bytes(seed: int = 0) -> bytes:
    # `seed` only varies the fill color (deterministically) so two TINY
    # fixtures in different evaluation cases are never coincidentally
    # byte-identical -- the image is still functionally "too small to be
    # useful evidence" regardless of its exact shade.
    shade = 80 + (seed % 120)
    return _encode_jpeg(Image.new("RGB", (20, 20), (shade, shade, shade)), quality=85)


def catalog_image_bytes(sku: str, quality: int = 92) -> bytes:
    fixture = _CATALOG_BY_SKU[sku]
    return _encode_jpeg(fixture.image_generator(), quality)


def screenshot_like_bytes(variant: str = "a", width: int = 640, height: int = 480) -> bytes:
    """A flat-color, hard-edge synthetic image with no natural photographic
    noise -- e.g. a screenshot or simple graphic. Deliberately included as a
    hard-negative fixture: this project's own digital-evidence-integrity
    signal has a documented false-positive mode on exactly this kind of
    image (see RISK_REGISTER.md DEI-2), and the evaluation dataset should
    measure that honestly rather than avoid triggering it."""
    from PIL import ImageDraw

    image = Image.new("RGB", (width, height), color=(250, 250, 250))
    draw = ImageDraw.Draw(image)
    w, h = width, height
    if variant == "a":
        draw.rectangle([w * 0.05, h * 0.05, w * 0.45, h * 0.45], fill=(20, 30, 160))
        draw.ellipse([w * 0.55, h * 0.5, w * 0.95, h * 0.9], fill=(200, 30, 30))
    else:
        draw.polygon(
            [(w * 0.5, h * 0.05), (w * 0.9, h * 0.6), (w * 0.1, h * 0.6)],
            fill=(20, 140, 40),
        )
    return _encode_jpeg(image, quality=90)


def recompress_bytes(source_bytes: bytes, quality: int) -> bytes:
    return _encode_jpeg(_decode(source_bytes), quality)


def brightness_shift_bytes(source_bytes: bytes, factor: float, quality: int = 90) -> bytes:
    from PIL import ImageEnhance

    image = ImageEnhance.Brightness(_decode(source_bytes)).enhance(factor)
    return _encode_jpeg(image, quality)


def minor_crop_bytes(source_bytes: bytes, quality: int = 90) -> bytes:
    image = _decode(source_bytes)
    w, h = image.size
    cropped = image.crop((int(w * 0.05), int(h * 0.05), int(w * 0.95), int(h * 0.95))).resize((w, h))
    return _encode_jpeg(cropped, quality)


def metadata_injected_bytes(seed: int, software_marker: str | None, quality: int = 85) -> bytes:
    """A natural photo with an injected EXIF `Software` tag -- pixels
    unmodified, metadata only. Used to exercise the digital-evidence
    -integrity signal's metadata-anomaly indicator in isolation from any
    pixel-level change."""
    image = _natural_photo(400, 300, seed)
    exif = image.getexif()
    if software_marker:
        exif[0x0131] = software_marker
    buf = BytesIO()
    image.save(buf, format="JPEG", quality=quality, exif=exif)
    return buf.getvalue()


def render_fixture(spec: EvidenceFixtureSpec, resolve: Callable[[str], bytes]) -> bytes:
    """Render one case's evidence bytes. `resolve(case_id) -> bytes` renders
    (or returns a cached render of) another case's own evidence -- used by
    the derived fixture kinds (RECOMPRESSED, DUPLICATE_*, BRIGHTNESS_SHIFT,
    MINOR_CROP), all of which start from an already-defined case's bytes
    rather than duplicating that case's own generation parameters."""
    kind = spec.kind
    if kind is FixtureKind.NATURAL_PHOTO:
        return natural_photo_bytes(seed=spec.seed, quality=spec.quality or 85)
    if kind is FixtureKind.SPLICED_PHOTO:
        return spliced_photo_bytes(seed=spec.seed, patch_seed=spec.patch_seed, quality=spec.quality or 85)
    if kind is FixtureKind.TINY:
        return tiny_image_bytes(seed=spec.seed or 0)
    if kind is FixtureKind.CATALOG_IMAGE:
        return catalog_image_bytes(spec.sku, quality=spec.quality or 92)
    if kind is FixtureKind.SCREENSHOT_LIKE:
        return screenshot_like_bytes(variant=spec.screenshot_variant or "a")
    if kind is FixtureKind.RECOMPRESSED:
        return recompress_bytes(resolve(spec.source_case_id), quality=spec.quality or 50)
    if kind is FixtureKind.DUPLICATE_EXACT:
        return resolve(spec.source_case_id)
    if kind is FixtureKind.DUPLICATE_RECOMPRESSED:
        return recompress_bytes(resolve(spec.source_case_id), quality=spec.quality or 40)
    if kind is FixtureKind.BRIGHTNESS_SHIFT:
        return brightness_shift_bytes(resolve(spec.source_case_id), factor=spec.brightness_factor or 1.3)
    if kind is FixtureKind.MINOR_CROP:
        return minor_crop_bytes(resolve(spec.source_case_id))
    if kind is FixtureKind.METADATA_INJECTED:
        return metadata_injected_bytes(seed=spec.seed, software_marker=spec.software_marker)
    raise ValueError(f"Unhandled fixture kind: {kind!r}")
