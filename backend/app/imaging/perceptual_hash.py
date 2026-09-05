"""
Perceptual image hashing (pHash) -- used by the evidence-reuse signal to
detect near-duplicate images (resized, recompressed, or lightly edited
copies), as distinct from cryptographic hashing (SHA-256), which only
detects byte-identical files.

Implemented directly with numpy (a 2D DCT-II via matrix multiplication)
rather than pulling in an external perceptual-hashing library, so the exact
algorithm is fully inspectable and adds no new runtime dependency beyond
what the project already requires (Pillow + numpy).

This is a classical, deterministic, well-understood technique -- not a
trained model, and not a substitute for the embedding-based similarity
search ARCHITECTURE.md describes for a later phase. See
app/signals/evidence_reuse.py for how the resulting hash is interpreted.
"""
from __future__ import annotations

import numpy as np
from PIL import Image


def _dct_matrix(n: int) -> np.ndarray:
    """The N x N DCT-II basis matrix, so a 2D DCT is `matrix @ data @ matrix.T`."""
    k = np.arange(n).reshape(-1, 1)
    x = np.arange(n).reshape(1, -1)
    return np.cos(np.pi / n * (x + 0.5) * k)


def compute_phash(image: Image.Image, hash_size: int = 8, highfreq_factor: int = 4) -> str:
    """Compute a perceptual hash for `image`, returned as a lowercase hex string.

    Standard pHash recipe:
    1. Downsample to a small, fixed size (hash_size * highfreq_factor per
       side) -- this alone makes the hash robust to the *original* image's
       resolution, since any resize of the same underlying image converges
       to (near-)the same small downsample.
    2. Take the 2D DCT-II of that downsample; low-frequency coefficients
       (top-left corner) capture coarse structure and are stable under mild
       recompression/edits, unlike raw pixel values.
    3. Threshold the low-frequency hash_size x hash_size block against its
       own mean to produce a `hash_size**2`-bit fingerprint.

    hash_size=8 (the default, and the only size this project currently uses --
    see Settings.reuse_hash_size) produces a 64-bit hash, 16 hex characters.
    """
    working_size = hash_size * highfreq_factor
    grayscale = image.convert("L").resize((working_size, working_size), Image.LANCZOS)
    pixels = np.asarray(grayscale, dtype=np.float64)

    dct_matrix = _dct_matrix(working_size)
    dct = dct_matrix @ pixels @ dct_matrix.T

    low_freq = dct[:hash_size, :hash_size].flatten()
    # Exclude the DC term (index 0 -- overall average brightness) from the
    # mean, per standard pHash practice: it carries no structural information
    # and would just bias the threshold toward brightness rather than shape.
    mean_val = (low_freq.sum() - low_freq[0]) / (low_freq.size - 1)
    bits = low_freq > mean_val

    bit_string = "".join("1" if bit else "0" for bit in bits)
    hex_digits = (hash_size * hash_size + 3) // 4
    return f"{int(bit_string, 2):0{hex_digits}x}"


def hamming_distance(hash_a: str, hash_b: str) -> int:
    """Number of differing bits between two same-length hex-encoded hashes."""
    int_a = int(hash_a, 16)
    int_b = int(hash_b, 16)
    return bin(int_a ^ int_b).count("1")
