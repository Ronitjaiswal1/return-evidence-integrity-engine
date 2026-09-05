from __future__ import annotations

import pytest
from PIL import Image

from app.config import Settings
from app.errors import ValidationError
from app.imaging.validation import sanitize_original_filename, validate_upload
from tests.conftest import make_image_bytes


@pytest.fixture()
def default_settings(tmp_path) -> Settings:
    return Settings(evidence_storage_dir=str(tmp_path))


def test_accepts_valid_jpeg(default_settings):
    data = make_image_bytes(width=200, height=200, fmt="JPEG")
    result = validate_upload(data, "image/jpeg", default_settings)
    assert result.image_format == "JPEG"
    assert result.width == 200
    assert result.height == 200
    assert len(result.sha256_hash) == 64


def test_accepts_valid_png(default_settings):
    data = make_image_bytes(width=64, height=64, fmt="PNG")
    result = validate_upload(data, "image/png", default_settings)
    assert result.image_format == "PNG"


def test_rejects_empty_file(default_settings):
    with pytest.raises(ValidationError):
        validate_upload(b"", "image/jpeg", default_settings)


def test_rejects_garbage_bytes(default_settings):
    with pytest.raises(ValidationError):
        validate_upload(b"not an image, just text pretending to be one" * 10, "image/jpeg", default_settings)


def test_rejects_oversized_file(default_settings):
    tiny_limit_settings = default_settings.model_copy(update={"max_upload_size_bytes": 100})
    data = make_image_bytes(width=200, height=200, fmt="JPEG")
    assert len(data) > 100
    with pytest.raises(ValidationError):
        validate_upload(data, "image/jpeg", tiny_limit_settings)


def test_rejects_too_small_dimensions(default_settings):
    tiny_dim_settings = default_settings.model_copy(update={"min_image_dimension_px": 500})
    data = make_image_bytes(width=200, height=200, fmt="JPEG")
    with pytest.raises(ValidationError):
        validate_upload(data, "image/jpeg", tiny_dim_settings)


def test_rejects_unsupported_format(default_settings):
    # BMP is a real, valid image format Pillow can decode, but it's not on
    # our allow-list -- this exercises the "decoded fine, but format not
    # allowed" rejection path distinctly from "failed to decode at all".
    from io import BytesIO

    buf = BytesIO()
    Image.new("RGB", (100, 100)).save(buf, format="BMP")
    with pytest.raises(ValidationError):
        validate_upload(buf.getvalue(), "image/bmp", default_settings)


def test_sanitize_filename_strips_path_components():
    # Only the final path component survives -- directory segments (including
    # traversal attempts like "../..") are discarded entirely, not merged in.
    assert sanitize_original_filename("../../etc/passwd") == "passwd"
    assert sanitize_original_filename("C:\\Users\\evil\\photo.jpg") == "photo.jpg"


def test_sanitize_filename_handles_missing_name():
    assert sanitize_original_filename(None) == "unnamed"
    assert sanitize_original_filename("") == "unnamed"


def test_declared_mime_mismatch_is_recorded_not_fatal(default_settings):
    # A PNG uploaded with a JPEG content-type header should still validate
    # (decoded bytes, not the header, are authoritative) but should record
    # the mismatch for transparency.
    data = make_image_bytes(width=100, height=100, fmt="PNG")
    result = validate_upload(data, "image/jpeg", default_settings)
    assert result.image_format == "PNG"
    assert result.mime_matches_declared is False
