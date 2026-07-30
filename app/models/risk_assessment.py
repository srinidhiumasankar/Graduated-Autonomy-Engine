import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.action import Action


class RiskAssessment(Base):
    """Represents a risk assessment generated for a specific action."""

    __tablename__ = "risk_assessments"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    action_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("actions.id"), unique=True, nullable=False
    )
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False)
    reversibility_score: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    data_scope_score: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    regulation_score: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    confidence_score: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    recommendation: Mapped[str] = mapped_column(
        String(50), nullable=False
    )
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    action: Mapped["Action"] = relationship("Action")
