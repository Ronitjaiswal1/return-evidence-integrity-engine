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

    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")


@lru_cache
def get_settings() -> Settings:
    return Settings()
