import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from app.models.action import Action
from app.services.audit_service import AuditService
from app.core.logging import get_logger

logger = get_logger(__name__)

# Global module-level storage to persist human reviews in-memory across service instantiations.
_reviews_db: Dict[UUID, Dict[str, Any]] = {}


class HumanReviewService:
    """Manages the review lifecycle for high-risk actions requiring manual intervention."""

    def __init__(
        self,
        session: Any = None,
        audit_service: Optional[AuditService] = None,
    ) -> None:
        """Initialize the Human Review Service.

        Args:
            session: Optional SQLAlchemy database Session.
            audit_service: Optional AuditService instance. Defaults to a new instance.
        """
        self.session = session
        self.audit_service = audit_service or AuditService(session)

    def submit_for_review(self, action: Any, decision_result: Dict[str, Any]) -> Dict[str, Any]:
        """Submit a high-risk action for manual review.

        Args:
            action: The action object or dictionary to evaluate.
            decision_result: The results dictionary returned by the DecisionEngine.

        Returns:
            The created review details dictionary.

        Raises:
            ValueError: If inputs are invalid or required attributes are missing.
        """
        if action is None:
            raise ValueError("Action cannot be None")
        if not decision_result:
            raise ValueError("Decision result cannot be empty or None")

        action_id = self._get_action_attribute(action, "id")
        if action_id is None:
            raise ValueError("Action must have a valid identifier 'id'")
        action_id_str = str(action_id)

        agent_name = str(self._get_action_attribute(action, "agent_name", "SYSTEM"))

        review_id = uuid.uuid4()
        review_record = {
            "review_id": review_id,
            "action_id": action_id_str,
            "assigned_reviewer": None,
            "reviewed_by": None,
            "status": "PENDING",
            "decision": decision_result.get("decision", "HUMAN_REVIEW"),
            "comments": None,
            "created_at": datetime.utcnow(),
            "completed_at": None,
            # Metadata for audit log reconstruction
            "risk_score": decision_result.get("risk_score"),
            "risk_level": decision_result.get("risk_level"),
            "recommendation": decision_result.get("recommendation"),
            "policy_used": decision_result.get("policy_used"),
            "factor_breakdown": decision_result.get("factor_breakdown"),
            "agent_name": agent_name,
        }

        _reviews_db[review_id] = review_record

        # Log decision submitted in AuditService
        try:
            self.audit_service.log_decision(
                action=action,
                decision_result={
                    **decision_result,
                    "decision": "PENDING",
                    "reason": f"Action submitted for human review. Reason: {decision_result.get('reason', '')}",
                },
                reviewer=None,
                review_status="PENDING",
            )
        except Exception as e:
            logger.error("Audit logging failed during review submission: %s", e, exc_info=True)

        logger.info("Submitted action %s for human review. Review ID: %s", action_id_str, review_id)
        return review_record

    def assign_reviewer(self, review_id: Any, reviewer_name: str) -> Dict[str, Any]:
        """Assign a reviewer to a pending human review request.

        Args:
            review_id: The UUID or string identifier of the review.
            reviewer_name: The name/identifier of the reviewer to assign.

        Returns:
            The updated review details dictionary.

        Raises:
            ValueError: If review is not found, already assigned, completed, or inputs are invalid.
        """
        review_uuid = self._coerce_uuid(review_id)
        if not review_uuid or review_uuid not in _reviews_db:
            raise ValueError(f"Human review not found for ID: {review_id}")

        if not reviewer_name or not isinstance(reviewer_name, str) or not reviewer_name.strip():
            raise ValueError("Reviewer name must be a non-empty string")

        review = _reviews_db[review_uuid]

        if review["status"] != "PENDING":
            raise ValueError(
                f"Reviewer can be assigned only once. Current review status: {review['status']}"
            )

        review["assigned_reviewer"] = reviewer_name.strip()
        review["status"] = "ASSIGNED"

        # Log transition to ASSIGNED in AuditService
        try:
            action = self._retrieve_or_mock_action(review)
            self.audit_service.log_decision(
                action=action,
                decision_result={
                    "risk_score": review.get("risk_score"),
                    "risk_level": review.get("risk_level"),
                    "recommendation": review.get("recommendation"),
                    "decision": "ASSIGNED",
                    "policy_used": review.get("policy_used"),
                    "factor_breakdown": review.get("factor_breakdown"),
                    "reason": f"Review assigned to {reviewer_name}.",
                },
                reviewer=reviewer_name,
                review_status="ASSIGNED",
            )
        except Exception as e:
            logger.error("Audit logging failed during reviewer assignment: %s", e, exc_info=True)

        logger.info("Human review %s assigned to reviewer %s.", review_uuid, reviewer_name)
        return review

    def approve_review(
        self, review_id: Any, reviewer_name: str, comments: Optional[str] = None
    ) -> Dict[str, Any]:
        """Approve a human review request.

        Only the assigned reviewer can approve.

        Args:
            review_id: The UUID or string identifier of the review.
            reviewer_name: The name/identifier of the reviewer approving.
            comments: Optional comments.

        Returns:
            The updated review details dictionary.

        Raises:
            ValueError: If inputs or operations are invalid.
        """
        review_uuid = self._coerce_uuid(review_id)
        if not review_uuid or review_uuid not in _reviews_db:
            raise ValueError(f"Human review not found for ID: {review_id}")

        if not reviewer_name or not isinstance(reviewer_name, str) or not reviewer_name.strip():
            raise ValueError("Reviewer name must be a non-empty string")

        review = _reviews_db[review_uuid]

        if review["status"] == "PENDING":
            raise ValueError("Review must be assigned before it can be approved")
        if review["status"] in ("APPROVED", "REJECTED"):
            raise ValueError("Completed reviews cannot be modified")

        if review["assigned_reviewer"] != reviewer_name.strip():
            raise ValueError(
                f"Only the assigned reviewer can approve this review. "
                f"Assigned: {review['assigned_reviewer']}. Provided: {reviewer_name}"
            )

        review["status"] = "APPROVED"
        review["reviewed_by"] = reviewer_name.strip()
        review["completed_at"] = datetime.utcnow()
        if comments:
            review["comments"] = comments

        # Log APPROVE to AuditService
        try:
            action = self._retrieve_or_mock_action(review)
            self.audit_service.log_decision(
                action=action,
                decision_result={
                    "risk_score": review.get("risk_score"),
                    "risk_level": review.get("risk_level"),
                    "recommendation": review.get("recommendation"),
                    "decision": "APPROVED",
                    "policy_used": review.get("policy_used"),
                    "factor_breakdown": review.get("factor_breakdown"),
                    "reason": f"Review approved by {reviewer_name}. Comments: {comments or 'None'}",
                },
                reviewer=reviewer_name,
                review_status="APPROVED",
            )
        except Exception as e:
            logger.error("Audit logging failed during review approval: %s", e, exc_info=True)

        logger.info("Human review %s approved by reviewer %s.", review_uuid, reviewer_name)
        return review

    def reject_review(
        self, review_id: Any, reviewer_name: str, comments: Optional[str] = None
    ) -> Dict[str, Any]:
        """Reject a human review request.

        Only the assigned reviewer can reject.

        Args:
            review_id: The UUID or string identifier of the review.
            reviewer_name: The name/identifier of the reviewer rejecting.
            comments: Optional comments.

        Returns:
            The updated review details dictionary.

        Raises:
            ValueError: If inputs or operations are invalid.
        """
        review_uuid = self._coerce_uuid(review_id)
        if not review_uuid or review_uuid not in _reviews_db:
            raise ValueError(f"Human review not found for ID: {review_id}")

        if not reviewer_name or not isinstance(reviewer_name, str) or not reviewer_name.strip():
            raise ValueError("Reviewer name must be a non-empty string")

        review = _reviews_db[review_uuid]

        if review["status"] == "PENDING":
            raise ValueError("Review must be assigned before it can be rejected")
        if review["status"] in ("APPROVED", "REJECTED"):
            raise ValueError("Completed reviews cannot be modified")

        if review["assigned_reviewer"] != reviewer_name.strip():
            raise ValueError(
                f"Only the assigned reviewer can reject this review. "
                f"Assigned: {review['assigned_reviewer']}. Provided: {reviewer_name}"
            )

        review["status"] = "REJECTED"
        review["reviewed_by"] = reviewer_name.strip()
        review["completed_at"] = datetime.utcnow()
        if comments:
            review["comments"] = comments

        # Log REJECT to AuditService
        try:
            action = self._retrieve_or_mock_action(review)
            self.audit_service.log_decision(
                action=action,
                decision_result={
                    "risk_score": review.get("risk_score"),
                    "risk_level": review.get("risk_level"),
                    "recommendation": review.get("recommendation"),
                    "decision": "REJECTED",
                    "policy_used": review.get("policy_used"),
                    "factor_breakdown": review.get("factor_breakdown"),
                    "reason": f"Review rejected by {reviewer_name}. Comments: {comments or 'None'}",
                },
                reviewer=reviewer_name,
                review_status="REJECTED",
            )
        except Exception as e:
            logger.error("Audit logging failed during review rejection: %s", e, exc_info=True)

        logger.info("Human review %s rejected by reviewer %s.", review_uuid, reviewer_name)
        return review

    def get_review(self, review_id: Any) -> Dict[str, Any]:
        """Retrieve a review request by its ID.

        Args:
            review_id: The UUID or string identifier.

        Returns:
            The review details dictionary.

        Raises:
            ValueError: If the review is not found.
        """
        review_uuid = self._coerce_uuid(review_id)
        if not review_uuid or review_uuid not in _reviews_db:
            raise ValueError(f"Human review not found for ID: {review_id}")
        return _reviews_db[review_uuid]

    def list_pending_reviews(self) -> List[Dict[str, Any]]:
        """List all pending/assigned human review requests that are not yet completed.

        Returns:
            A list of incomplete human review dictionaries.
        """
        return [r for r in _reviews_db.values() if r["status"] in ("PENDING", "ASSIGNED")]

    def list_completed_reviews(self) -> List[Dict[str, Any]]:
        """List all completed human review requests (approved or rejected).

        Returns:
            A list of completed human review dictionaries.
        """
        return [r for r in _reviews_db.values() if r["status"] in ("APPROVED", "REJECTED")]

    def _coerce_uuid(self, val: Any) -> Optional[UUID]:
        """Safely coerce any input ID value into a UUID object."""
        if isinstance(val, UUID):
            return val
        if isinstance(val, str):
            try:
                return UUID(val)
            except ValueError:
                pass
        return None

    def _retrieve_or_mock_action(self, review: Dict[str, Any]) -> Any:
        """Helper to load the action from the database or construct a mock if not persisted."""
        action = None
        if self.session is not None:
            try:
                action = self.session.get(Action, review["action_id"])
            except Exception:
                pass
        if action is None:
            action = {
                "id": review["action_id"],
                "agent_name": review.get("agent_name", "SYSTEM"),
                "status": review["status"],
            }
        return action

    def _get_action_attribute(self, action: Any, attr: str, default: Any = None) -> Any:
        """Safely extract an attribute from the action payload regardless of its type."""
        if isinstance(action, dict):
            return action.get(attr, default)

        # Try Pydantic V2/V1 model dump methods
        if hasattr(action, "model_dump"):
            try:
                return action.model_dump().get(attr, default)
            except Exception:
                pass
        if hasattr(action, "dict"):
            try:
                return action.dict().get(attr, default)
            except Exception:
                pass

        # Try standard object attribute
        return getattr(action, attr, default)
