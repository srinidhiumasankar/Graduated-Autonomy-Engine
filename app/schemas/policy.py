from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PolicyBase(BaseModel):
    """Shared fields for the Policy resource."""

    model_config = ConfigDict(from_attributes=True)

    domain: str = Field(..., min_length=1, max_length=100)
    regulation_weight: int = Field(default=0, ge=0, le=100)
    enabled: bool = True
    description: str | None = None


class PolicyCreate(PolicyBase):
    """Fields required to create a new Policy."""

    pass


class PolicyUpdate(BaseModel):
    """All fields optional for partial updates."""

    model_config = ConfigDict(from_attributes=True)

    domain: str | None = Field(default=None, min_length=1, max_length=100)
    regulation_weight: int | None = Field(default=None, ge=0, le=100)
    enabled: bool | None = None
    description: str | None = None


class PolicyResponse(PolicyBase):
    """Full Policy representation including database fields."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
