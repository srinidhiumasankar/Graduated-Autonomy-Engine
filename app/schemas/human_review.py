from datetime import datetime
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


DecisionType = Literal["APPROVED", "REJECTED", "ESCALATED", "PENDING"]


class HumanReviewBase(BaseModel):
    """Shared fields for the HumanReview resource."""

    model_config = ConfigDict(from_attributes=True)

    action_id: UUID
    reviewer_name: str = Field(..., min_length=1, max_length=100)
    reviewer_comments: str | None = None
    decision: DecisionType


class HumanReviewCreate(HumanReviewBase):
    """Fields required to create a new HumanReview."""

    reviewed_at: datetime | None = None


class HumanReviewUpdate(BaseModel):
    """All fields optional for partial updates."""

    model_config = ConfigDict(from_attributes=True)

    reviewer_name: str | None = Field(default=None, min_length=1, max_length=100)
    reviewer_comments: str | None = None
    decision: DecisionType | None = None
    reviewed_at: datetime | None = None


class HumanReviewResponse(HumanReviewBase):
    """Full HumanReview representation including database fields."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reviewed_at: datetime | None
    created_at: datetime
