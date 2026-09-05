"""
Classical (non-learned) visual feature representation for the product/SKU
consistency signal.

Why not an embedding model (e.g. CLIP)? ARCHITECTURE.md Section 5 names
embedding similarity as the eventual approach for Signal 3, and
RISK_REGISTER.md's ENG-1 already flags that a full `torch` + CLIP install is
heavy and slow to set up under hackathon time pressure. Phase 2B is
explicitly scoped as "the first practical baseline" (see the Phase 2B task
brief), so this module deliberately uses only dependencies already in the
project (Pillow + numpy) rather than adding a large ML dependency now. This
is a real, working similarity signal -- not a placeholder -- just a simpler
one than the eventual embedding-based upgrade (tracked in TODO.md).

Method: a simple background-subtracted color/shape descriptor.

An earlier version of this module used raw grid-cell color means and a raw
hue histogram over the whole image. Empirically (see the module test suite
and the Phase 2B implementation notes in PROJECT_STATE.md), that approach
was dominated by the shared, mostly-neutral background present in most
product photography: cross-product similarity between five clearly
different demo products came out at 0.93-0.99, barely distinguishable from
same-product similarity (~0.999) -- not a usable signal. This version
instead:

1. Estimates a background color from the four corner patches of a small
   thumbnail (a common product-photography convention: corners are
   background, the product is roughly centered).
2. Builds a foreground mask: pixels whose Euclidean RGB distance from the
   background estimate exceeds a fixed threshold.
3. Computes three feature groups, each 16-dimensional over a 4x4 grid:
   a. Foreground fraction per cell -- a coarse shape/silhouette signal,
      independent of color, robust to background dominance by
      construction.
   b. Mean foreground RGB per cell, collapsed to a single **hue** value per
      cell (falling back to the global foreground hue, or 0.0 if there is
      no foreground at all) -- coarse color-by-location, ignoring
      background color entirely.
   c. A global hue histogram computed only over foreground pixels --
      overall palette, independent of layout.

Total: 48 dimensions (16 + 16 + 16).

Similarity: cosine similarity between the two 48-dim vectors, clipped to
[0, 1] (in practice already non-negative since all components are
non-negative; the clip is defensive, not load-bearing).

Known, untested-by-this-baseline limitations (see RISK_REGISTER.md's
"Product/SKU Consistency Signal" section for the full list):
- The background estimate assumes a roughly uniform background sampled
  from the four corners; a photo with the product touching a corner, or a
  highly non-uniform/cluttered background, will degrade the foreground
  mask.
- Sensitive to a full 90-degree-class rotation of the whole frame (the grid
  is axis-aligned and position-sensitive), though not to the photographed
  object itself being reoriented within an otherwise similar frame.
- Two visually-similar-but-different products in the same category (e.g.
  two different black backpacks) may still score above the mismatch
  threshold -- this baseline compares coarse foreground color/shape, not
  product identity.
This module has been tested (see tests/unit/test_product_features.py) for
tolerance to: minor cropping, moderate brightness shift, and JPEG
recompression, and for discrimination between the five demo catalog
products. It has NOT been tested for: rotation, cluttered/non-uniform
backgrounds, or visually-similar-different-product discrimination -- those
are documented as open risks, not claimed as solved.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

FEATURE_VERSION = "catalog-features-v3"

_THUMBNAIL_SIZE = (64, 64)
_GRID_SIZE = 4
_HUE_BINS = 16
_BACKGROUND_DISTANCE_THRESHOLD = 40.0  # Euclidean RGB distance; see rationale above
_CORNER_PATCH_SIZE = 6  # px, on the 64x64 thumbnail
_FEATURE_DIMENSIONS = (_GRID_SIZE * _GRID_SIZE) * 2 + _HUE_BINS  # 16 + 16 + 16 = 48


def _estimate_background_color(rgb_array: np.ndarray) -> np.ndarray:
    """Median color of the four corner patches -- a robust background estimate
    that tolerates one corner accidentally overlapping the product."""
    size = _CORNER_PATCH_SIZE
    corners = [
        rgb_array[:size, :size, :],
        rgb_array[:size, -size:, :],
        rgb_array[-size:, :size, :],
        rgb_array[-size:, -size:, :],
    ]
    samples = np.concatenate([c.reshape(-1, 3) for c in corners], axis=0)
    return np.median(samples, axis=0)


def _rgb_to_hue(rgb: np.ndarray) -> float:
    """Hue (0-255 scale, matching PIL's HSV convention) of a single averaged
    RGB color. Achromatic (gray/black/white) colors have an ill-defined hue;
    returns 0.0 for those, which is an acceptable simplification since the
    hue histogram feature (computed per-pixel, not on averages) carries the
    real palette signal."""
    r, g, b = rgb / 255.0
    maximum, minimum = max(r, g, b), min(r, g, b)
    delta = maximum - minimum
    if delta < 1e-6:
        return 0.0
    if maximum == r:
        hue = 60.0 * (((g - b) / delta) % 6.0)
    elif maximum == g:
        hue = 60.0 * (((b - r) / delta) + 2.0)
    else:
        hue = 60.0 * (((r - g) / delta) + 4.0)
    return (hue / 360.0) * 255.0


def compute_product_features(image: Image.Image) -> list[float]:
    """Compute the 48-dim background-subtracted color/shape descriptor for `image`."""
    thumbnail = image.convert("RGB").resize(_THUMBNAIL_SIZE, Image.BILINEAR)
    rgb_array = np.asarray(thumbnail, dtype=np.float64)  # (H, W, 3)

    background = _estimate_background_color(rgb_array)
    distance = np.linalg.norm(rgb_array - background, axis=2)
    foreground_mask = distance > _BACKGROUND_DISTANCE_THRESHOLD

    height, width, _ = rgb_array.shape
    cell_h, cell_w = height // _GRID_SIZE, width // _GRID_SIZE

    fraction_features: list[float] = []
    hue_by_cell_features: list[float] = []
    for grid_y in range(_GRID_SIZE):
        for grid_x in range(_GRID_SIZE):
            y0, y1 = grid_y * cell_h, (grid_y + 1) * cell_h
            x0, x1 = grid_x * cell_w, (grid_x + 1) * cell_w
            cell_mask = foreground_mask[y0:y1, x0:x1]
            cell_rgb = rgb_array[y0:y1, x0:x1, :]

            fraction_features.append(float(cell_mask.mean()))

            # A cell with no foreground pixels contributes 0.0 (deliberately
            # NOT a whole-image fallback average -- an earlier version used
            # the global foreground hue here, which made nearly-empty grids
            # from *different* products look artificially similar, since
            # most of their 16 cells all repeated the same large constant).
            # Scaled to [0, 1] to match the other two feature groups' range,
            # since this vector is combined with them below.
            if cell_mask.any():
                cell_hue = _rgb_to_hue(cell_rgb[cell_mask].mean(axis=0)) / 255.0
            else:
                cell_hue = 0.0
            hue_by_cell_features.append(cell_hue)

    if foreground_mask.any():
        fg_hsv_hue = np.asarray(thumbnail.convert("HSV"), dtype=np.float64)[:, :, 0][foreground_mask]
        histogram, _ = np.histogram(fg_hsv_hue, bins=_HUE_BINS, range=(0, 255))
        hue_total = histogram.sum()
        histogram_features = (histogram / hue_total).tolist() if hue_total > 0 else [0.0] * _HUE_BINS
    else:
        histogram_features = [0.0] * _HUE_BINS

    # Each of the three feature groups is L2-normalized *independently*
    # before concatenation. Without this, raw magnitude differences between
    # groups let one group dominate the eventual cosine similarity
    # regardless of the other two -- empirically, un-normalized hue values
    # swamped the shape (fraction) signal entirely (see module docstring).
    # Normalizing each group to a unit vector first means all three
    # contribute comparably.
    features = (
        _l2_normalize(fraction_features)
        + _l2_normalize(hue_by_cell_features)
        + _l2_normalize(histogram_features)
    )
    assert len(features) == _FEATURE_DIMENSIONS
    return features


def _l2_normalize(values: list[float]) -> list[float]:
    array = np.asarray(values, dtype=np.float64)
    norm = float(np.linalg.norm(array))
    if norm == 0.0:
        return [0.0] * len(values)
    return (array / norm).tolist()


def cosine_similarity(vector_a: list[float], vector_b: list[float]) -> float:
    """Cosine similarity between two equal-length feature vectors, clipped to [0, 1]."""
    a = np.asarray(vector_a, dtype=np.float64)
    b = np.asarray(vector_b, dtype=np.float64)
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    similarity = float(np.dot(a, b) / (norm_a * norm_b))
    return max(0.0, min(1.0, similarity))
