from __future__ import annotations

from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.db import Base, get_db


@pytest.fixture()
def settings(tmp_path):
    def _get_settings_override():
        return Settings(
            database_url="sqlite://",
            evidence_storage_dir=str(tmp_path / "evidence"),
        )

    return _get_settings_override()


@pytest.fixture()
def db_session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False)


@pytest.fixture()
def client(settings, db_session_factory):
    from app.main import app

    def override_get_settings():
        return settings

    def override_get_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_settings] = override_get_settings
    app.dependency_overrides[get_db] = override_get_db

    # Patch the module-level `settings` used directly inside route modules
    # (evidence.py / analysis.py import get_settings via Depends already,
    # so overriding the dependency above is sufficient).

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def make_image_bytes(
    width: int = 400,
    height: int = 300,
    fmt: str = "JPEG",
    color: tuple[int, int, int] = (120, 130, 140),
    checker: bool = False,
) -> bytes:
    """Build a real, decodable in-memory test image."""
    image = Image.new("RGB", (width, height), color=color)
    if checker:
        pixels = image.load()
        for y in range(height):
            for x in range(width):
                if (x // 8 + y // 8) % 2 == 0:
                    pixels[x, y] = (255, 255, 255)
                else:
                    pixels[x, y] = (0, 0, 0)
    buf = BytesIO()
    image.save(buf, format=fmt)
    return buf.getvalue()
