from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.claim import ClaimReasonCategory, ClaimStatus
from app.schemas.evidence import EvidenceRead


class ClaimCreate(BaseModel):
    order_reference: str = Field(min_length=1, max_length=200)
    claim_reason_category: ClaimReasonCategory = ClaimReasonCategory.OTHER
    claim_reason_text: str | None = Field(default=None, max_length=2000)


class ClaimRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    order_reference: str
    claim_reason_category: ClaimReasonCategory
    claim_reason_text: str | None
    status: ClaimStatus
    created_at: datetime


class ClaimDetail(ClaimRead):
    evidence: list[EvidenceRead] = Field(default_factory=list)
