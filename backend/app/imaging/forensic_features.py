"""
Image-forensic indicators for the digital-evidence-integrity signal -- Phase 2D.

Three genuinely-computed, classical (non-learned) indicators, each documented
with what it actually measures and what it does NOT prove on its own. None of
these is a standalone "this image is fake" classifier -- see
app.signals.digital_evidence_integrity for how they're combined into one
signal, and RISK_REGISTER.md's "Digital Evidence Integrity Signal" section
for the full list of known failure modes.

1. Error Level Analysis (ELA) local-anomaly indicator
   -----------------------------------------------------
   Re-saves the image as a JPEG at a fixed reference quality and measures the
   per-pixel absolute difference from the original ("error level"). A single,
   uniformly-compressed photograph produces a roughly SPATIALLY UNIFORM error
   map -- every region attenuates by about the same amount under a resave,
   because every region has been through the same number of JPEG generations.
   A region that was compressed independently before being composited into
   the rest of the image (a spliced/pasted patch, or a differently-exported
   crop) typically attenuates DIFFERENTLY from its surroundings, producing a
   local outlier in the per-cell error map. This module measures exactly
   that: the image is divided into a fixed grid, and the indicator is how far
   the most extreme grid cell's mean error deviates from the image's overall
   mean error, as a ratio.

   Verified empirically on this project's own controlled fixtures (see
   tests/unit/test_forensic_features.py): a single-generation, uniformly
   compressed photo and a photo that was UNIFORMLY recompressed a second time
   (the whole image resaved at a different quality, no local editing) both
   produce a low deviation ratio (~0.09-0.15 on this project's fixtures) --
   confirming that ordinary recompression alone, with no local edit, does NOT
   trigger this indicator. A photo with a genuinely spliced patch (a region
   pre-compressed separately, then pasted in before the final save) produces
   a markedly higher ratio (~0.87 on the same fixtures). These are
   engineering-baseline reference points from this project's own synthetic
   fixtures, not a validated detector threshold for real-world evidence.

   Known limitations: uniform, whole-image transformations (a single global
   recompression, resize, or filter) do NOT trigger this indicator by design
   -- it only measures LOCAL inconsistency, which is a deliberate choice to
   avoid flagging ordinary phone-camera/messaging-app recompression as
   suspicious. It can miss a splice that happens to be compressed at a
   similar quality to its surroundings, and it can be triggered by
   legitimate local variation (a very smooth sky next to a highly textured
   subject, a flat product-photography background) that has nothing to do
   with editing.

2. Local noise-consistency indicator
   -----------------------------------
   Splits the image into a fixed grid, computes a Laplacian-variance-based
   texture/noise estimate for each cell independently (the same well-known
   classical blur/texture estimator app.signals.baseline_quality uses for
   the whole image, applied per-cell here), and reports the coefficient of
   variation (std / mean) across cells. A photo with roughly uniform texture
   throughout (the normal case) has a low coefficient of variation; a photo
   containing one or more regions with a distinctly different noise/texture
   character than the rest (e.g. a smoothed-over or denoised patch pasted
   into a noisier photo) has a higher one.

   Known limitations: entirely legitimate photos can have genuinely uneven
   texture (a blurred background behind a sharp subject, a smooth product
   against a textured backdrop) and will show a high coefficient of variation
   with no editing involved at all. This is why it is one weak, corroborating
   indicator among several, never used alone.

3. JPEG quantization-table descriptive indicator
   ------------------------------------------------
   For JPEG-format images only (Pillow exposes the embedded quantization
   tables via `Image.quantization`), records the mean quantization-step size
   for the luminance and chrominance tables and their ratio, purely as
   descriptive diagnostic information. This does NOT attempt to reverse
   -engineer a "JPEG quality" percentage or detect double-compression from
   the table shape -- doing that reliably needs a much larger reference
   corpus this project does not have, and Pillow's `quantization` attribute
   only exposes one whole-image set of tables (it cannot see a differently
   -compressed region pasted into a final single-generation JPEG). Its only
   real use here is flagging when quantization data is entirely ABSENT from
   an image whose declared format is JPEG, which is unusual for a normally
   -encoded photo (though not proof of anything -- some re-encoders omit or
   replace the tables).
"""
from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np
from PIL import Image

_MIN_GRID_CELL_DIMENSION_PX = 3


@dataclass(frozen=True)
class ElaIndicators:
    available: bool
    global_mean_error: float | None = None
    max_cell_mean_error: float | None = None
    min_cell_mean_error: float | None = None
    max_deviation_ratio: float | None = None
    reason: str | None = None

    def as_dict(self) -> dict:
        if not self.available:
            return {"available": False, "reason": self.reason}
        return {
            "available": True,
            "global_mean_error": self.global_mean_error,
            "max_cell_mean_error": self.max_cell_mean_error,
            "min_cell_mean_error": self.min_cell_mean_error,
            "max_deviation_ratio": self.max_deviation_ratio,
        }


@dataclass(frozen=True)
class NoiseConsistencyIndicators:
    available: bool
    mean_cell_variance: float | None = None
    coefficient_of_variation: float | None = None
    cell_count: int | None = None
    reason: str | None = None

    def as_dict(self) -> dict:
        if not self.available:
            return {"available": False, "reason": self.reason}
        return {
            "available": True,
            "mean_cell_variance": self.mean_cell_variance,
            "coefficient_of_variation": self.coefficient_of_variation,
            "cell_count": self.cell_count,
        }


@dataclass(frozen=True)
class QuantizationIndicators:
    available: bool
    luma_mean_step: float | None = None
    chroma_mean_step: float | None = None
    chroma_luma_ratio: float | None = None
    reason: str | None = None

    def as_dict(self) -> dict:
        if not self.available:
            return {"available": False, "reason": self.reason}
        return {
            "available": True,
            "luma_mean_step": self.luma_mean_step,
            "chroma_mean_step": self.chroma_mean_step,
            "chroma_luma_ratio": self.chroma_luma_ratio,
        }


def _cell_bounds(dimension: int, grid_size: int) -> list[tuple[int, int]]:
    step = dimension // grid_size
    return [(i * step, dimension if i == grid_size - 1 else (i + 1) * step) for i in range(grid_size)]


def compute_ela_indicators(
    rgb_image: Image.Image, *, quality: int, grid_size: int
) -> ElaIndicators:
    """Error-Level-Analysis local-anomaly indicator. See module docstring."""
    width, height = rgb_image.size
    if width // grid_size < _MIN_GRID_CELL_DIMENSION_PX or height // grid_size < _MIN_GRID_CELL_DIMENSION_PX:
        return ElaIndicators(available=False, reason="image_too_small_for_grid")

    buffer = io.BytesIO()
    rgb_image.save(buffer, format="JPEG", quality=quality)
    buffer.seek(0)
    with Image.open(buffer) as recompressed:
        recompressed_rgb = recompressed.convert("RGB")
        original_arr = np.asarray(rgb_image, dtype=np.float32)
        recompressed_arr = np.asarray(recompressed_rgb, dtype=np.float32)

    diff = np.abs(original_arr - recompressed_arr).mean(axis=2)
    row_bounds = _cell_bounds(diff.shape[0], grid_size)
    col_bounds = _cell_bounds(diff.shape[1], grid_size)

    cell_means = [
        float(diff[r0:r1, c0:c1].mean())
        for r0, r1 in row_bounds
        for c0, c1 in col_bounds
    ]
    global_mean = float(diff.mean())
    max_cell = max(cell_means)
    min_cell = min(cell_means)
    max_deviation = max(abs(max_cell - global_mean), abs(min_cell - global_mean))
    ratio = max_deviation / (global_mean + 1e-6)

    return ElaIndicators(
        available=True,
        global_mean_error=round(global_mean, 4),
        max_cell_mean_error=round(max_cell, 4),
        min_cell_mean_error=round(min_cell, 4),
        max_deviation_ratio=round(float(ratio), 4),
    )


def _laplacian_variance(gray_cell: np.ndarray) -> float:
    if gray_cell.shape[0] < _MIN_GRID_CELL_DIMENSION_PX or gray_cell.shape[1] < _MIN_GRID_CELL_DIMENSION_PX:
        return 0.0
    center = gray_cell[1:-1, 1:-1]
    up = gray_cell[:-2, 1:-1]
    down = gray_cell[2:, 1:-1]
    left = gray_cell[1:-1, :-2]
    right = gray_cell[1:-1, 2:]
    laplacian = 4.0 * center - up - down - left - right
    return float(np.var(laplacian))


def compute_noise_consistency_indicators(
    grayscale_array: np.ndarray, *, grid_size: int
) -> NoiseConsistencyIndicators:
    """Per-cell texture/noise consistency indicator. See module docstring."""
    height, width = grayscale_array.shape
    if width // grid_size < _MIN_GRID_CELL_DIMENSION_PX or height // grid_size < _MIN_GRID_CELL_DIMENSION_PX:
        return NoiseConsistencyIndicators(available=False, reason="image_too_small_for_grid")

    row_bounds = _cell_bounds(height, grid_size)
    col_bounds = _cell_bounds(width, grid_size)

    variances = [
        _laplacian_variance(grayscale_array[r0:r1, c0:c1])
        for r0, r1 in row_bounds
        for c0, c1 in col_bounds
    ]
    variances_arr = np.array(variances, dtype=np.float64)
    mean_v = float(variances_arr.mean())
    std_v = float(variances_arr.std())
    coefficient = std_v / (mean_v + 1e-6)

    return NoiseConsistencyIndicators(
        available=True,
        mean_cell_variance=round(mean_v, 2),
        coefficient_of_variation=round(coefficient, 4),
        cell_count=len(variances),
    )


def compute_quantization_indicators(pil_image: Image.Image) -> QuantizationIndicators:
    """Descriptive JPEG quantization-table indicator. See module docstring."""
    quantization = getattr(pil_image, "quantization", None)
    if not quantization:
        return QuantizationIndicators(available=False, reason="no_quantization_table_present")

    luma_table = quantization.get(0)
    chroma_table = quantization.get(1)
    if not luma_table or not chroma_table:
        return QuantizationIndicators(available=False, reason="incomplete_quantization_tables")

    luma_mean = float(np.mean(luma_table))
    chroma_mean = float(np.mean(chroma_table))
    ratio = chroma_mean / (luma_mean + 1e-6)

    return QuantizationIndicators(
        available=True,
        luma_mean_step=round(luma_mean, 2),
        chroma_mean_step=round(chroma_mean, 2),
        chroma_luma_ratio=round(ratio, 4),
    )
