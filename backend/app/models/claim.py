from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, Float, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class ClaimReasonCategory(str, enum.Enum):
    DAMAGED = "DAMAGED"
    WRONG_ITEM = "WRONG_ITEM"
    NOT_AS_DESCRIBED = "NOT_AS_DESCRIBED"
    DEFECTIVE = "DEFECTIVE"
    OTHER = "OTHER"


class ClaimStatus(str, enum.Enum):
    CREATED = "CREATED"
    EVIDENCE_UPLOADED = "EVIDENCE_UPLOADED"
    ANALYZED = "ANALYZED"


def _uuid() -> str:
    return uuid.uuid4().hex


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    order_reference: Mapped[str] = mapped_column(String(200))
    claim_reason_category: Mapped[ClaimReasonCategory] = mapped_column(
        Enum(ClaimReasonCategory), default=ClaimReasonCategory.OTHER
    )
    claim_reason_text: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # Not a foreign key to products.sku deliberately: an unknown/typo'd SKU,
    # or a claim created before a SKU was chosen, must be storable and must
    # surface as a signal-level INSUFFICIENT_EVIDENCE result (see
    # app.signals.sku_consistency), not a database integrity error.
    product_sku: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Additive field, Phase 2E-B: the claimed order/return value, needed for
    # the risk aggregator's `potential_exposure_inr` (see
    # app.aggregation.aggregator). Nullable -- a claim created before this
    # field existed, or one where no value was ever recorded, must not
    # fabricate an exposure figure; the aggregator reports exposure as
    # unavailable rather than guessing when this is None.
    claim_value_inr: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Optional isolation key (sent as the `X-Workspace-Id` header -- see
    # app.api.deps.get_workspace_id). Claims in one workspace are listed, and
    # compared for evidence reuse, only against claims in the same workspace;
    # NULL is the default shared workspace, so callers that never send the
    # header see exactly the pre-workspace behaviour. This is what lets one
    # hosted demo serve many visitors without each seeing the others' uploads.
    workspace_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[ClaimStatus] = mapped_column(Enum(ClaimStatus), default=ClaimStatus.CREATED)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    evidence: Mapped[list["Evidence"]] = relationship(  # noqa: F821
        back_populates="claim", cascade="all, delete-orphan"
    )
