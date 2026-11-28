from __future__ import annotations

import re

from fastapi import Header

from app.config import Settings, get_settings
from app.db import get_db
from app.errors import ValidationError

__all__ = ["get_db", "get_settings", "get_workspace_id", "Settings"]

_WORKSPACE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def get_workspace_id(x_workspace_id: str | None = Header(default=None)) -> str | None:
    """The caller's workspace, from the optional `X-Workspace-Id` header.

    Absent (or blank) means the default shared workspace (None). A present
    value must be 8-64 URL-safe characters, so it can't smuggle anything
    unexpected into queries or logs.
    """
    if x_workspace_id is None or not x_workspace_id.strip():
        return None
    value = x_workspace_id.strip()
    if not _WORKSPACE_ID_PATTERN.fullmatch(value):
        raise ValidationError("X-Workspace-Id must be 8-64 characters of A-Z, a-z, 0-9, '-' or '_'.")
    return value
