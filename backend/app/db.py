from __future__ import annotations

from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine():
    settings = get_settings()
    connect_args: dict = {}
    if settings.database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        # Ensure the parent directory for a file-based SQLite DB exists.
        if ":memory:" not in settings.database_url:
            db_path = settings.database_url.split("sqlite:///", 1)[-1]
            Path(db_path).resolve().parent.mkdir(parents=True, exist_ok=True)
    return create_engine(settings.database_url, connect_args=connect_args)


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def init_db() -> None:
    # Phase 1 uses create_all for zero-friction local setup instead of a
    # migration tool (Alembic). Tracked in RISK_REGISTER.md / TODO.md as a
    # Phase 2 item once the schema needs to evolve without dropping data.
    from app import models  # noqa: F401  (ensure models are registered on Base)

    Base.metadata.create_all(bind=engine)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
