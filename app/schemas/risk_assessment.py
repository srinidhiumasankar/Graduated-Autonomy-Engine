from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RiskAssessmentBase(BaseModel):
    """Shared fields for the RiskAssessment resource."""

    model_config = ConfigDict(from_attributes=True)

    action_id: UUID
    risk_score: int = Field(..., ge=0, le=100)
    reversibility_score: int = Field(default=0, ge=0, le=100)
    data_scope_score: int = Field(default=0, ge=0, le=100)
    regulation_score: int = Field(default=0, ge=0, le=100)
    confidence_score: int = Field(default=0, ge=0, le=100)
    recommendation: str = Field(..., min_length=1, max_length=50)
    explanation: str | None = None


class RiskAssessmentCreate(RiskAssessmentBase):
    """Fields required to create a new RiskAssessment."""

    pass


class RiskAssessmentUpdate(BaseModel):
    """All fields optional for partial updates."""

    model_config = ConfigDict(from_attributes=True)

    action_id: UUID | None = None
    risk_score: int | None = Field(default=None, ge=0, le=100)
    reversibility_score: int | None = Field(default=None, ge=0, le=100)
    data_scope_score: int | None = Field(default=None, ge=0, le=100)
    regulation_score: int | None = Field(default=None, ge=0, le=100)
    confidence_score: int | None = Field(default=None, ge=0, le=100)
    recommendation: str | None = Field(default=None, min_length=1, max_length=50)
    explanation: str | None = None


class RiskAssessmentResponse(RiskAssessmentBase):
    """Full RiskAssessment representation including database fields."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
