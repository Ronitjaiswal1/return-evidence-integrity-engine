from __future__ import annotations

from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, inspect, text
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
    _add_missing_columns()

    # Idempotent: only inserts demo catalog products that don't already
    # exist (see app.catalog.seed). Needs its own session since init_db()
    # runs before any request-scoped session exists (e.g. at app startup).
    from app.catalog.seed import seed_demo_catalog
    from app.config import get_settings

    session = SessionLocal()
    try:
        seed_demo_catalog(session, get_settings())
    finally:
        session.close()


def _add_missing_columns() -> None:
    """Additive upgrades for databases created before a column existed.

    create_all() creates missing tables but never alters existing ones, so a
    local app.db from an earlier build would lack newer nullable columns.
    Each entry here is a nullable column added after the first release;
    adding it is safe and idempotent. (A real migration tool -- Alembic --
    is still the tracked follow-up in TODO.md.)
    """
    additive_columns = {"claims": {"workspace_id": "VARCHAR(64)"}}
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table, columns in additive_columns.items():
            if not inspector.has_table(table):
                continue
            existing = {col["name"] for col in inspector.get_columns(table)}
            for name, ddl_type in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl_type}"))


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
