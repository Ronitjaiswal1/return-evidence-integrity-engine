"""
Metadata-anomaly indicators for the digital-evidence-integrity signal -- Phase 2D.

Purpose: inspect whatever EXIF metadata an uploaded image happens to carry
for a small number of GENUINELY COMPUTABLE anomaly indicators:

- an image-editing-software marker in the EXIF `Software` tag
- a logically inconsistent pair of EXIF timestamps (the file's "last modified"
  timestamp predates its own "originally created" timestamp)

What this module explicitly does NOT do, per the Phase 2D brief:

- It never treats MISSING EXIF as an anomaly. Most normal web/messaging
  pipelines (WhatsApp, browser re-uploads, screenshots, many e-commerce
  upload widgets) strip EXIF entirely from perfectly legitimate photos --
  `exif_present=False` is the common case, not a suspicious one.
- It never claims that the presence of an editing-software tag proves the
  underlying photo content was digitally manipulated. Many completely
  legitimate photos pass through an editor (cropping, rotating, brightness)
  for entirely mundane reasons before being uploaded as evidence. This is
  recorded as a weak, named indicator only -- never as a verdict.
- It never infers anything from a *missing* timestamp pair; the
  inconsistency check only fires when both timestamps are present and
  parse successfully.

Camera-written EXIF conventionally nests `DateTimeOriginal` (0x9003) and
`DateTimeDigitized` (0x9004) inside the "Exif" sub-IFD (tag 0x8769), while
`DateTime` (0x0132, the file's last-modified stamp) sits at the top level.
Some tools instead write all three at the top level. Both locations are
checked so a real, well-formed EXIF block is not missed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from PIL import Image

# A small, explicit set of well-known image-editing tool name fragments.
# This is a NAME-STRING match against the EXIF `Software` tag only -- it is
# not a content-based manipulation detector, and it cannot see tools that
# don't identify themselves (or that were deliberately stripped/altered).
_EDITING_SOFTWARE_MARKERS = (
    "photoshop",
    "gimp",
    "lightroom",
    "snapseed",
    "picsart",
    "affinity photo",
    "paint.net",
    "canva",
    "pixlr",
    "facetune",
)

_EXIF_SOFTWARE_TAG = 0x0131
_EXIF_DATETIME_TAG = 0x0132
_EXIF_DATETIME_ORIGINAL_TAG = 0x9003
_EXIF_DATETIME_DIGITIZED_TAG = 0x9004
_EXIF_SUB_IFD_TAG = 0x8769

_EXIF_DATETIME_FORMAT = "%Y:%m:%d %H:%M:%S"


@dataclass(frozen=True)
class MetadataIndicators:
    exif_present: bool
    software_tag_present: bool
    editing_software_detected: bool
    matched_software_marker: str | None
    datetime_modified: str | None
    datetime_original: str | None
    timestamp_inconsistent: bool
    timestamp_inconsistency_reason: str | None

    def as_dict(self) -> dict:
        return {
            "exif_present": self.exif_present,
            "software_tag_present": self.software_tag_present,
            "editing_software_detected": self.editing_software_detected,
            "matched_software_marker": self.matched_software_marker,
            "timestamp_inconsistent": self.timestamp_inconsistent,
            "timestamp_inconsistency_reason": self.timestamp_inconsistency_reason,
        }


def _parse_exif_datetime(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip(), _EXIF_DATETIME_FORMAT)
    except (ValueError, TypeError):
        return None


def _detect_editing_software(software_value: object) -> str | None:
    if not isinstance(software_value, str):
        return None
    lowered = software_value.lower()
    for marker in _EDITING_SOFTWARE_MARKERS:
        if marker in lowered:
            return marker
    return None


def extract_metadata_indicators(pil_image: Image.Image) -> MetadataIndicators:
    """Read whatever EXIF is present and compute the two indicators above.

    Never raises: any EXIF parsing failure is treated as "no metadata
    available", exactly like a photo that never had EXIF in the first place.
    """
    try:
        exif = pil_image.getexif()
    except Exception:  # noqa: BLE001 -- EXIF parsing is best-effort, never fatal
        exif = {}

    exif_present = bool(exif) and len(exif) > 0

    software_value = exif.get(_EXIF_SOFTWARE_TAG) if exif_present else None
    matched_marker = _detect_editing_software(software_value)

    datetime_modified_raw = exif.get(_EXIF_DATETIME_TAG) if exif_present else None

    datetime_original_raw = exif.get(_EXIF_DATETIME_ORIGINAL_TAG) if exif_present else None
    if datetime_original_raw is None and exif_present:
        try:
            sub_ifd = exif.get_ifd(_EXIF_SUB_IFD_TAG)
            datetime_original_raw = sub_ifd.get(_EXIF_DATETIME_ORIGINAL_TAG)
        except Exception:  # noqa: BLE001 -- sub-IFD access is best-effort
            datetime_original_raw = None

    timestamp_inconsistent = False
    inconsistency_reason: str | None = None
    modified_dt = _parse_exif_datetime(datetime_modified_raw)
    original_dt = _parse_exif_datetime(datetime_original_raw)
    if modified_dt is not None and original_dt is not None and modified_dt < original_dt:
        timestamp_inconsistent = True
        inconsistency_reason = "modify_timestamp_precedes_original_timestamp"

    return MetadataIndicators(
        exif_present=exif_present,
        software_tag_present=isinstance(software_value, str) and bool(software_value.strip()),
        editing_software_detected=matched_marker is not None,
        matched_software_marker=matched_marker,
        datetime_modified=datetime_modified_raw if isinstance(datetime_modified_raw, str) else None,
        datetime_original=datetime_original_raw if isinstance(datetime_original_raw, str) else None,
        timestamp_inconsistent=timestamp_inconsistent,
        timestamp_inconsistency_reason=inconsistency_reason,
    )
