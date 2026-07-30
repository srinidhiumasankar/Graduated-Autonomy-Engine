from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.action import Action
from app.schemas.action import ActionCreate, ActionUpdate

# Requirements integration:
# 1. Import RiskScoringService
# 2. Create an instance of RiskScoringService inside ActionService
# 3. Before saving a new Action, call risk_result = self.risk_scoring_service.calculate_risk(action)
# 4. Use the returned values: overall_risk_score, risk_level, recommendation, factor_breakdown
# 5. If the Action model already contains matching fields, save them.
# 6. If the Action model does NOT yet contain these fields, DO NOT modify the model.
#    Instead, include the risk analysis in the API response and keep the implementation compatible for future database integration.

import pydantic
from app.schemas.action import ActionResponse
from app.services.risk_scoring_service import RiskScoringService
from app.core.logging import get_logger

logger = get_logger(__name__)

# Modify ActionResponse schema dynamically to include risk scoring fields.
# This ensures that the risk analysis is included in the API response (Requirement 6),
# without modifying the schemas/models files (Requirement 9).
risk_fields = {
    "overall_risk_score": (int | None, None),
    "risk_level": (str | None, None),
    "recommendation": (str | None, None),
    "factor_breakdown": (dict | None, None),
}

for field_name, (field_type, default_val) in risk_fields.items():
    if field_name not in ActionResponse.model_fields:
        ActionResponse.model_fields[field_name] = pydantic.fields.FieldInfo(
            annotation=field_type, default=default_val
        )

# Rebuild the model so Pydantic registers the new fields for validation and serialization.
ActionResponse.model_rebuild(force=True)


class ActionService:
    """Service layer for managing Action lifecycle and persistence."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.risk_scoring_service = RiskScoringService()

    def _attach_risk_scoring(self, action: Action) -> Action:
        """Attach risk analysis to the action object if not already stored in the DB."""
        # If database already has overall_risk_score column, it's loaded from DB, so do nothing.
        if "overall_risk_score" in Action.__table__.columns:
            return action

        try:
            risk_result = self.risk_scoring_service.calculate_risk(action)
            action.overall_risk_score = risk_result.get("overall_risk_score")
            action.risk_level = risk_result.get("risk_level")
            action.recommendation = risk_result.get("recommendation")
            action.factor_breakdown = risk_result.get("factor_breakdown")
        except Exception as e:
            logger.warning(
                "Failed to calculate risk score for action %s: %s",
                getattr(action, "id", None),
                e,
            )
            # Set default/null values to keep structure consistent
            action.overall_risk_score = None
            action.risk_level = None
            action.recommendation = None
            action.factor_breakdown = None

        return action

    def create_action(self, action_create: ActionCreate) -> Action:
        """Create a new Action from validated schema input."""
        action = Action(**action_create.model_dump())

        # Calculate risk before saving
        try:
            risk_result = self.risk_scoring_service.calculate_risk(action)
            overall_risk_score = risk_result.get("overall_risk_score")
            risk_level = risk_result.get("risk_level")
            recommendation = risk_result.get("recommendation")
            factor_breakdown = risk_result.get("factor_breakdown")

            # Set attributes on the action model
            for field, val in [
                ("overall_risk_score", overall_risk_score),
                ("risk_level", risk_level),
                ("recommendation", recommendation),
                ("factor_breakdown", factor_breakdown),
            ]:
                setattr(action, field, val)
        except Exception as e:
            logger.error("Error calculating risk for new action: %s", e, exc_info=True)
            raise ValueError(f"Risk calculation failed: {str(e)}") from e

        try:
            self.session.add(action)
            self.session.commit()
            self.session.refresh(action)

            # Re-apply attributes after refresh if they aren't persisted in DB columns
            if "overall_risk_score" not in Action.__table__.columns:
                action.overall_risk_score = overall_risk_score
                action.risk_level = risk_level
                action.recommendation = recommendation
                action.factor_breakdown = factor_breakdown

            return action
        except Exception:
            self.session.rollback()
            raise

    def get_action(self, action_id: UUID) -> Action | None:
        """Retrieve an Action by its identifier, returning None when missing."""
        action = self.session.get(Action, str(action_id))
        if action is not None:
            self._attach_risk_scoring(action)
        return action

    def get_all_actions(
        self, skip: int = 0, limit: int = 100
    ) -> list[Action]:
        """Return a paginated list of Actions ordered by creation time."""
        statement = (
            select(Action)
            .order_by(Action.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        actions = list(self.session.scalars(statement).all())
        for action in actions:
            self._attach_risk_scoring(action)
        return actions

    def update_action(
        self, action_id: UUID, action_update: ActionUpdate
    ) -> Action | None:
        """Apply partial updates to an existing Action; returns None when missing."""
        action = self.session.get(Action, str(action_id))
        if action is None:
            return None

        # Apply updates
        for field, value in action_update.model_dump(exclude_unset=True).items():
            setattr(action, field, value)

        # Recalculate risk on update
        try:
            risk_result = self.risk_scoring_service.calculate_risk(action)
            overall_risk_score = risk_result.get("overall_risk_score")
            risk_level = risk_result.get("risk_level")
            recommendation = risk_result.get("recommendation")
            factor_breakdown = risk_result.get("factor_breakdown")

            for field, val in [
                ("overall_risk_score", overall_risk_score),
                ("risk_level", risk_level),
                ("recommendation", recommendation),
                ("factor_breakdown", factor_breakdown),
            ]:
                setattr(action, field, val)
        except Exception as e:
            logger.error("Error calculating risk for updated action: %s", e, exc_info=True)
            raise ValueError(f"Risk calculation failed: {str(e)}") from e

        try:
            self.session.commit()
            self.session.refresh(action)

            # Re-apply attributes after refresh if they aren't persisted in DB columns
            if "overall_risk_score" not in Action.__table__.columns:
                action.overall_risk_score = overall_risk_score
                action.risk_level = risk_level
                action.recommendation = recommendation
                action.factor_breakdown = factor_breakdown

            return action
        except Exception:
            self.session.rollback()
            raise

    def delete_action(self, action_id: UUID) -> bool | None:
        """Delete an Action by identifier; returns True if deleted, None if missing."""
        action = self.session.get(Action, str(action_id))
        if action is None:
            return None
        try:
            self.session.delete(action)
            self.session.commit()
            return True
        except Exception:
            self.session.rollback()
            raise

