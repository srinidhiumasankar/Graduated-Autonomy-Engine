from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ActionBase(BaseModel):
    """Shared fields for the Action resource."""

    model_config = ConfigDict(from_attributes=True)

    agent_name: str = Field(..., min_length=1, max_length=100)
    action_type: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1)
    domain: str = Field(..., min_length=1, max_length=100)
    records_affected: int = Field(default=1, ge=0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    submitted_by: str | None = Field(default=None, max_length=100)


class ActionCreate(ActionBase):
    """Fields required to create a new Action."""

    status: str | None = Field(default="PENDING", max_length=50)


class ActionUpdate(BaseModel):
    """All fields optional for partial updates."""

    model_config = ConfigDict(from_attributes=True)

    agent_name: str | None = Field(default=None, min_length=1, max_length=100)
    action_type: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, min_length=1)
    domain: str | None = Field(default=None, min_length=1, max_length=100)
    records_affected: int | None = Field(default=None, ge=0)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    submitted_by: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, max_length=50)


class ActionResponse(ActionBase):
    """Full Action representation including database fields."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    created_at: datetime
    updated_at: datetime
