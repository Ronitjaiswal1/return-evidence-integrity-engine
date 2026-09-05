from __future__ import annotations

from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.catalog.seed import seed_demo_catalog
from app.config import Settings, get_settings
from app.db import Base, get_db


@pytest.fixture()
def settings(tmp_path):
    def _get_settings_override():
        return Settings(
            database_url="sqlite://",
            evidence_storage_dir=str(tmp_path / "evidence"),
        )

    return _get_settings_override()


@pytest.fixture()
def db_session_factory(tmp_path):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    # Seed the demo catalog once per test DB, so SKU-consistency tests (and
    # anything exercising run_analysis end to end) have real catalog
    # products and reference-image feature vectors to compare against.
    seed_session = factory()
    seed_demo_catalog(
        seed_session, Settings(catalog_storage_dir=str(tmp_path / "catalog_seed"))
    )
    seed_session.close()

    return factory


@pytest.fixture()
def client(settings, db_session_factory):
    from app.main import app

    def override_get_settings():
        return settings

    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_settings] = override_get_settings
    app.dependency_overrides[get_db] = override_get_db

    # Patch the module-level `settings` used directly inside route modules
    # (evidence.py / analysis.py import get_settings via Depends already,
    # so overriding the dependency above is sufficient).

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def make_image_bytes(
    width: int = 400,
    height: int = 300,
    fmt: str = "JPEG",
    color: tuple[int, int, int] = (120, 130, 140),
    checker: bool = False,
) -> bytes:
    """Build a real, decodable in-memory test image."""
    image = Image.new("RGB", (width, height), color=color)
    if checker:
        pixels = image.load()
        for y in range(height):
            for x in range(width):
                if (x // 8 + y // 8) % 2 == 0:
                    pixels[x, y] = (255, 255, 255)
                else:
                    pixels[x, y] = (0, 0, 0)
    buf = BytesIO()
    image.save(buf, format=fmt)
    return buf.getvalue()


def make_structured_image(variant: str = "a", size: tuple[int, int] = (640, 480)) -> Image.Image:
    """A deterministic, geometrically distinctive test image (not a training
    or fraud-evidence fixture -- a software test fixture only, used to give
    the perceptual-hash tests real, non-trivial low-frequency structure to
    distinguish. "a" and "b" are deliberately laid out very differently so
    unrelated-image tests have a large, reliable Hamming distance."""
    image = Image.new("RGB", size, color=(250, 250, 250))
    draw = ImageDraw.Draw(image)
    w, h = size
    if variant == "a":
        draw.rectangle([w * 0.05, h * 0.05, w * 0.45, h * 0.45], fill=(20, 30, 160))
        draw.ellipse([w * 0.55, h * 0.5, w * 0.95, h * 0.9], fill=(200, 30, 30))
    else:
        draw.polygon(
            [(w * 0.5, h * 0.05), (w * 0.9, h * 0.6), (w * 0.1, h * 0.6)],
            fill=(20, 140, 40),
        )
        draw.rectangle([w * 0.6, h * 0.65, w * 0.95, h * 0.95], fill=(140, 20, 140))
    return image


def make_structured_image_bytes(
    variant: str = "a",
    size: tuple[int, int] = (640, 480),
    fmt: str = "JPEG",
    quality: int = 90,
) -> bytes:
    buf = BytesIO()
    make_structured_image(variant, size).save(buf, format=fmt, quality=quality)
    return buf.getvalue()


def make_natural_photo_bytes(
    width: int = 400, height: int = 300, seed: int = 1, quality: int = 85
) -> bytes:
    """A synthetic but photo-LIKE image (smooth gradient + per-pixel
    Gaussian noise), used specifically by the digital-evidence-integrity
    signal's tests -- unlike make_image_bytes/make_structured_image_bytes
    (flat colors, hard geometric edges), this has plausible photographic
    noise texture, which the forensic indicators (ELA, noise consistency)
    need to behave meaningfully. A flat-color/hard-edge test image is a
    documented false-positive case for those indicators (see
    RISK_REGISTER.md's "Digital Evidence Integrity Signal" section) -- it is
    not a "normal photograph" from this signal's point of view."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width]
    base = xx / width * 120 + yy / height * 80 + 40
    noise = rng.normal(0, 8, size=(height, width))
    channel_noise = rng.normal(0, 6, size=(height, width, 3))
    arr = np.clip(base[..., None] + noise[..., None] + channel_noise, 0, 255).astype(np.uint8)
    buf = BytesIO()
    Image.fromarray(arr, "RGB").save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def make_spliced_photo_bytes(width: int = 400, height: int = 300, final_quality: int = 85) -> bytes:
    """A controlled "digitally modified" fixture: a 100x100 patch from a
    different source image, pre-compressed heavily on its own before being
    pasted into a never-independently-compressed background, then the whole
    composite saved once. This is the genuine, explainable splice scenario
    Error-Level-Analysis is designed to catch -- see
    app.imaging.forensic_features's module docstring."""
    rng = np.random.default_rng(1)
    yy, xx = np.mgrid[0:height, 0:width]
    base = xx / width * 120 + yy / height * 80 + 40
    bg_noise = rng.normal(0, 8, size=(height, width))
    bg_arr = np.clip(
        base[..., None] + bg_noise[..., None] + rng.normal(0, 6, size=(height, width, 3)), 0, 255
    ).astype(np.uint8)
    background = Image.fromarray(bg_arr, "RGB")

    rng2 = np.random.default_rng(2)
    patch_noise = rng2.normal(0, 8, size=(height, width))
    patch_arr = np.clip(
        base[..., None] + patch_noise[..., None] + rng2.normal(0, 6, size=(height, width, 3)), 0, 255
    ).astype(np.uint8)
    patch_source = Image.fromarray(patch_arr, "RGB")
    patch_buf = BytesIO()
    patch_source.save(patch_buf, format="JPEG", quality=15)
    patch_buf.seek(0)
    precompressed_patch = Image.open(patch_buf).convert("RGB")

    composite = background.copy()
    composite.paste(precompressed_patch.crop((50, 50, 150, 150)), (200, 150))
    out = BytesIO()
    composite.save(out, format="JPEG", quality=final_quality)
    return out.getvalue()
