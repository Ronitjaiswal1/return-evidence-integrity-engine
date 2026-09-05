"""
Validation for untrusted, user-uploaded image files.

Every uploaded file is treated as hostile input:
- size is bounded before anything else touches it
- the declared Content-Type is only a cheap pre-filter, never trusted alone
- the authoritative check is that Pillow can fully decode the bytes AND the
  decoded format is on our allow-list
- PIL's built-in decompression-bomb guard (Image.MAX_IMAGE_PIXELS) is left
  enabled and explicitly handled
- filenames from the client are never used to build a filesystem path
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, UnidentifiedImageError

from app.config import Settings
from app.errors import ValidationError

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

_FORMAT_TO_EXTENSION = {
    "JPEG": "jpg",
    "PNG": "png",
    "WEBP": "webp",
}

_FORMAT_TO_MIME = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}


@dataclass(frozen=True)
class ValidatedImage:
    pil_image: Image.Image
    image_format: str
    extension: str
    width: int
    height: int
    sha256_hash: str
    exif_present: bool
    file_size_bytes: int
    declared_mime_type: str
    mime_matches_declared: bool


def sanitize_original_filename(filename: str | None) -> str:
    """Keep the client's filename only as display metadata -- never as a storage path."""
    if not filename:
        return "unnamed"
    # Strip any directory components a hostile or confused client might send.
    base = filename.replace("\\", "/").rsplit("/", 1)[-1]
    base = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return base[:255] or "unnamed"


def validate_upload(
    file_bytes: bytes,
    declared_content_type: str | None,
    settings: Settings,
) -> ValidatedImage:
    """Validate raw upload bytes and return a decoded, trustworthy image record.

    Raises ValidationError with a client-safe message for every rejection path.
    Never raises a raw PIL/OS exception to the caller.
    """
    size = len(file_bytes)
    if size == 0:
        raise ValidationError("Uploaded file is empty.")
    if size > settings.max_upload_size_bytes:
        max_mb = settings.max_upload_size_bytes / (1024 * 1024)
        raise ValidationError(f"Uploaded file exceeds the {max_mb:.1f} MB size limit.")

    declared_mime = (declared_content_type or "").lower().split(";", 1)[0].strip()

    # Step 1: verify() checks structural integrity without fully decoding pixel
    # data. It invalidates the file object afterwards, so a fresh handle is
    # needed for the real decode.
    try:
        with Image.open(BytesIO(file_bytes)) as probe:
            probe.verify()
    except Image.DecompressionBombError as exc:
        raise ValidationError("Image exceeds the maximum allowed pixel count.") from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise ValidationError("File is not a valid or supported image.") from exc

    # Step 2: reopen and fully decode. verify() alone can miss truncated pixel
    # data in some formats, so .load() forces the actual decode to happen here
    # rather than lazily failing later, mid-pipeline.
    try:
        image = Image.open(BytesIO(file_bytes))
        image.load()
    except Image.DecompressionBombError as exc:
        raise ValidationError("Image exceeds the maximum allowed pixel count.") from exc
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise ValidationError("File is not a valid or supported image.") from exc

    image_format = (image.format or "").upper()
    if image_format not in settings.allowed_image_formats:
        raise ValidationError(
            f"Unsupported image format '{image_format or 'unknown'}'. "
            f"Allowed formats: {', '.join(settings.allowed_image_formats)}."
        )

    width, height = image.size
    if width < settings.min_image_dimension_px or height < settings.min_image_dimension_px:
        raise ValidationError(
            f"Image dimensions {width}x{height} are too small to be a usable photo."
        )
    if width > settings.max_image_dimension_px or height > settings.max_image_dimension_px:
        raise ValidationError(
            f"Image dimensions {width}x{height} exceed the maximum allowed "
            f"{settings.max_image_dimension_px}px per side."
        )

    exif_present = False
    try:
        exif = image.getexif()
        exif_present = bool(exif) and len(exif) > 0
    except Exception:  # noqa: BLE001 -- EXIF parsing is best-effort metadata, never fatal
        exif_present = False

    sha256_hash = hashlib.sha256(file_bytes).hexdigest()
    expected_mime = _FORMAT_TO_MIME.get(image_format)
    mime_matches_declared = bool(declared_mime) and declared_mime == expected_mime

    return ValidatedImage(
        pil_image=image,
        image_format=image_format,
        extension=_FORMAT_TO_EXTENSION.get(image_format, image_format.lower()),
        width=width,
        height=height,
        sha256_hash=sha256_hash,
        exif_present=exif_present,
        file_size_bytes=size,
        declared_mime_type=declared_mime or "unknown",
        mime_matches_declared=mime_matches_declared,
    )
