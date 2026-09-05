"""Deterministic preprocessing/normalization applied before signal analysis."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

from app.config import Settings


@dataclass(frozen=True)
class PreprocessedImage:
    rgb_image: Image.Image
    grayscale_array: np.ndarray
    processed_width: int
    processed_height: int


def preprocess_image(pil_image: Image.Image, settings: Settings) -> PreprocessedImage:
    """Normalize an already-validated image for analysis.

    - Converts to RGB (evidence signals should not care about palette/CMYK/etc.).
    - Caps the working copy's largest dimension to bound compute cost; this is
      a performance normalization, not a quality judgment, and the *original*
      validated width/height are what get persisted and reported.
    """
    rgb = pil_image.convert("RGB")

    max_dim = max(rgb.width, rgb.height)
    if max_dim > settings.preprocess_max_dimension_px:
        scale = settings.preprocess_max_dimension_px / max_dim
        new_size = (max(1, round(rgb.width * scale)), max(1, round(rgb.height * scale)))
        rgb = rgb.resize(new_size, Image.BILINEAR)

    grayscale = rgb.convert("L")
    grayscale_array = np.asarray(grayscale, dtype=np.float32)

    return PreprocessedImage(
        rgb_image=rgb,
        grayscale_array=grayscale_array,
        processed_width=rgb.width,
        processed_height=rgb.height,
    )
