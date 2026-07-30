from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AuditLogBase(BaseModel):
    """Shared fields for the AuditLog resource."""

    model_config = ConfigDict(from_attributes=True)

    action_id: UUID
    event_type: str = Field(..., min_length=1, max_length=100)
    actor: str = Field(..., min_length=1, max_length=100)
    previous_status: str | None = Field(default=None, max_length=50)
    new_status: str = Field(..., min_length=1, max_length=50)
    message: str | None = None
    metadata: dict[str, Any] | None = None


class AuditLogCreate(AuditLogBase):
    """Fields required to create a new AuditLog entry."""

    pass


class AuditLogUpdate(BaseModel):
    """All fields optional for partial updates."""

    model_config = ConfigDict(from_attributes=True)

    event_type: str | None = Field(default=None, min_length=1, max_length=100)
    actor: str | None = Field(default=None, min_length=1, max_length=100)
    previous_status: str | None = Field(default=None, max_length=50)
    new_status: str | None = Field(default=None, min_length=1, max_length=50)
    message: str | None = None
    metadata: dict[str, Any] | None = None


class AuditLogResponse(AuditLogBase):
    """Full AuditLog representation including database fields."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
