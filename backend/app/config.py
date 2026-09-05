"""
Application configuration, loaded from environment variables.

Phase 1 note: DATABASE_URL defaults to a local SQLite file so the project
runs with zero external setup. ARCHITECTURE.md specifies Postgres (+pgvector)
as the target production store; SQLAlchemy is used as the ORM layer
specifically so switching DATABASE_URL to a Postgres DSN later does not
require rewriting model or service code. This is a pragmatic Phase 1
implementation choice, not an architecture change.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"

    database_url: str = f"sqlite:///{BACKEND_ROOT / 'data' / 'app.db'}"

    evidence_storage_dir: str = str(BACKEND_ROOT / "data" / "evidence")

    # Untrusted-upload guardrails.
    max_upload_size_bytes: int = 8 * 1024 * 1024  # 8 MB
    allowed_mime_types: tuple[str, ...] = ("image/jpeg", "image/png", "image/webp")
    allowed_image_formats: tuple[str, ...] = ("JPEG", "PNG", "WEBP")
    min_image_dimension_px: int = 8  # below this, an upload is rejected outright as not a real image
    max_image_dimension_px: int = 8000  # above this, rejected to avoid decompression-bomb-style abuse

    # Baseline signal thresholds. These are documented heuristics, not values
    # calibrated against any labeled dataset -- see ARCHITECTURE.md Section 11.
    signal_min_useful_dimension_px: int = 128
    signal_sharpness_reference_variance: float = 500.0
    signal_full_quality_pixel_count: int = 800 * 600
    preprocess_max_dimension_px: int = 2048

    baseline_model_version: str = "baseline-evidence-quality-v1.0.0"

    # Evidence-reuse (pHash) signal settings -- Phase 2A. hash_size=8 gives a
    # 64-bit perceptual hash (see app.imaging.perceptual_hash.compute_phash).
    #
    # The two distance thresholds below are a DOCUMENTED ENGINEERING BASELINE,
    # not a value calibrated against any labeled fraud dataset -- none exists
    # for this project (ARCHITECTURE.md Section 11). They follow the general
    # convention in perceptual-hashing literature/tooling for a 64-bit pHash:
    # a handful of differing bits (roughly <=5) after resize/recompression of
    # the *same* image is common, while unrelated images typically differ in
    # roughly 20-32 of the 64 bits (near the ~32-bit "random chance" midpoint
    # for an 8x8 DCT hash). A threshold around 12 bits leaves a wide, cautious
    # margin between "same image, mildly altered" and "different image" while
    # erring toward flagging borderline cases for human review rather than
    # silently clearing them. These numbers WILL need revisiting once real
    # evaluation data exists (see IMPLEMENTATION_PLAN.md Step 11) -- do not
    # cite them as validated fraud-detection thresholds.
    reuse_hash_size: int = 8
    reuse_high_similarity_max_distance: int = 5
    reuse_possible_reuse_max_distance: int = 12
    reuse_model_version: str = "reuse-phash-v1"

    # Product/SKU consistency signal settings -- Phase 2B. The catalog is a
    # small, fixed DEMO/DEVELOPMENT catalog (see app/catalog/fixtures.py),
    # never real merchant data.
    catalog_storage_dir: str = str(BACKEND_ROOT / "data" / "catalog")

    # The two similarity thresholds below are a DOCUMENTED ENGINEERING
    # BASELINE, empirically derived only from this project's own five demo
    # catalog fixtures (see app/imaging/product_features.py's module
    # docstring for the feature method) -- NOT validated against any real
    # product photography or any labeled fraud dataset, neither of which
    # exists for this project. Empirically, on the demo fixtures: the same
    # product under minor crop/brightness/recompression stays >=0.94
    # similar even under an adverse reframing test; the two
    # most-visually-confusable *different* demo products (a black backpack
    # and black headphones -- both dark, blob-shaped, similar layout) peak
    # at 0.889. The thresholds below sit just outside that observed range,
    # deliberately erring toward SKU_REVIEW over a confident verdict for
    # anything in the ambiguous middle. These numbers WILL need revisiting
    # once real evaluation data exists -- do not cite them as validated.
    sku_match_min_similarity: float = 0.90
    sku_review_min_similarity: float = 0.75
    sku_consistency_model_version: str = "sku-consistency-v1"

    # Claim/evidence consistency signal settings -- Phase 2C. Layer 1 (the
    # deterministic taxonomy/rule baseline, app/claims/taxonomy.py +
    # app/signals/claim_evidence_consistency.py) always runs and needs no
    # configuration. Layer 2 (optional semantic-analyzer assistance) is
    # OFF by default and stays off unless a real analyzer is registered in
    # code -- there is no VLM/LLM client wired into this project, no API key
    # handling, and no paid external dependency added by this phase (see
    # PROJECT_STATE.md "VLM support status"). This flag exists so a future
    # phase can gate a real analyzer behind an explicit, documented,
    # env-controlled switch rather than always-on-by-default.
    claim_consistency_semantic_analysis_enabled: bool = False
    claim_consistency_model_version: str = "claim-evidence-consistency-v1"

    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")


@lru_cache
def get_settings() -> Settings:
    return Settings()
