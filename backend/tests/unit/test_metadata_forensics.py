from __future__ import annotations

from io import BytesIO

from PIL import Image

from app.imaging.metadata_forensics import extract_metadata_indicators


def _plain_image() -> Image.Image:
    return Image.new("RGB", (200, 200), (120, 130, 140))


def _roundtrip(image: Image.Image, exif=None) -> Image.Image:
    buf = BytesIO()
    if exif is not None:
        image.save(buf, format="JPEG", exif=exif)
    else:
        image.save(buf, format="JPEG")
    buf.seek(0)
    return Image.open(buf)


def test_no_exif_is_not_an_anomaly():
    image = _roundtrip(_plain_image())
    indicators = extract_metadata_indicators(image)

    assert indicators.exif_present is False
    assert indicators.editing_software_detected is False
    assert indicators.timestamp_inconsistent is False


def test_editing_software_marker_detected():
    image = _plain_image()
    exif = image.getexif()
    exif[0x0131] = "Adobe Photoshop 24.0"
    loaded = _roundtrip(image, exif=exif)

    indicators = extract_metadata_indicators(loaded)

    assert indicators.exif_present is True
    assert indicators.editing_software_detected is True
    assert indicators.matched_software_marker == "photoshop"


def test_non_editing_software_tag_is_not_flagged():
    image = _plain_image()
    exif = image.getexif()
    exif[0x0131] = "Google Pixel 8 Camera"
    loaded = _roundtrip(image, exif=exif)

    indicators = extract_metadata_indicators(loaded)

    assert indicators.software_tag_present is True
    assert indicators.editing_software_detected is False
    assert indicators.matched_software_marker is None


def test_consistent_timestamps_are_not_flagged():
    image = _plain_image()
    exif = image.getexif()
    exif[0x0132] = "2024:01:15 10:00:00"
    exif[0x9003] = "2024:01:10 10:00:00"
    loaded = _roundtrip(image, exif=exif)

    indicators = extract_metadata_indicators(loaded)

    assert indicators.timestamp_inconsistent is False


def test_modify_before_original_is_flagged_inconsistent():
    image = _plain_image()
    exif = image.getexif()
    exif[0x0132] = "2024:01:10 10:00:00"  # modified
    exif[0x9003] = "2024:01:15 10:00:00"  # "originally created" after modify -- illogical
    loaded = _roundtrip(image, exif=exif)

    indicators = extract_metadata_indicators(loaded)

    assert indicators.timestamp_inconsistent is True
    assert indicators.timestamp_inconsistency_reason == "modify_timestamp_precedes_original_timestamp"


def test_missing_one_timestamp_is_not_flagged():
    """Only one of the pair present -- nothing to compare, so no inconsistency."""
    image = _plain_image()
    exif = image.getexif()
    exif[0x0132] = "2024:01:10 10:00:00"
    loaded = _roundtrip(image, exif=exif)

    indicators = extract_metadata_indicators(loaded)

    assert indicators.timestamp_inconsistent is False


def test_unparseable_timestamp_does_not_crash():
    image = _plain_image()
    exif = image.getexif()
    exif[0x0132] = "not-a-real-timestamp"
    exif[0x9003] = "2024:01:15 10:00:00"
    loaded = _roundtrip(image, exif=exif)

    indicators = extract_metadata_indicators(loaded)

    assert indicators.timestamp_inconsistent is False


def test_as_dict_never_exposes_raw_timestamps():
    """Structured diagnostics should not leak raw EXIF timestamp strings --
    only the boolean/flag interpretation -- keeping the API response minimal
    and avoiding incidental customer-device metadata exposure."""
    image = _plain_image()
    exif = image.getexif()
    exif[0x0132] = "2024:01:10 10:00:00"
    exif[0x9003] = "2024:01:15 10:00:00"
    loaded = _roundtrip(image, exif=exif)

    payload = extract_metadata_indicators(loaded).as_dict()

    assert "datetime_modified" not in payload
    assert "datetime_original" not in payload
    assert payload["timestamp_inconsistent"] is True
