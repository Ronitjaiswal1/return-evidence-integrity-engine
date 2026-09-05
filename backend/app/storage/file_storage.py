"""Safe on-disk storage for evidence files.

Storage paths are always built server-side from a generated evidence id and a
format-derived extension -- the client-supplied filename never participates
in path construction, which rules out path-traversal via a crafted filename.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from app.errors import StorageError


def ensure_storage_dir(storage_dir: str) -> Path:
    path = Path(storage_dir).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_file_path(storage_dir: str, file_id: str, extension: str) -> Path:
    """Build a storage path from a server-generated id and extension only --
    used for both evidence uploads and catalog reference images. Never takes
    client-supplied input, which is what rules out path traversal."""
    safe_ext = "".join(ch for ch in extension if ch.isalnum()) or "bin"
    return ensure_storage_dir(storage_dir) / f"{file_id}.{safe_ext}"


def write_atomic(dest_path: Path, data: bytes) -> None:
    """Write bytes to dest_path without ever leaving a partially-written file in place."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(dest_path.parent), prefix=".upload-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as tmp_file:
            tmp_file.write(data)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_name, dest_path)
    except OSError as exc:
        raise StorageError("Failed to persist uploaded evidence file.") from exc
    finally:
        if os.path.exists(tmp_name):
            os.remove(tmp_name)


def read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise StorageError("Failed to read stored evidence file.") from exc
