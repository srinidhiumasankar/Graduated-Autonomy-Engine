import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from app.models.action import Action
from app.services.audit_service import AuditService
from app.core.logging import get_logger

logger = get_logger(__name__)

# Global module-level storage to persist confirmations across service instantiations in-memory.
# Maps confirmation_id (UUID) to a dict of confirmation details.
_confirmations_db: Dict[UUID, Dict[str, Any]] = {}


class ConfirmationService:
    """Manages the lifecycle and confirmation state for actions requiring user approval."""

    def __init__(
        self,
        session: Any = None,
        audit_service: Optional[AuditService] = None,
    ) -> None:
        """Initialize the Confirmation Service.

        Args:
            session: Optional SQLAlchemy database Session.
            audit_service: Optional AuditService instance. Defaults to a new instance.
        """
        self.session = session
        self.audit_service = audit_service or AuditService(session)

    def create_confirmation(self, action: Any, decision_result: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new confirmation request for an action.

        Args:
            action: The action object or dictionary to evaluate.
            decision_result: The results dictionary returned by the DecisionEngine.

        Returns:
            The created confirmation details dictionary.

        Raises:
            ValueError: If inputs are invalid or required attributes are missing.
        """
        if action is None:
            raise ValueError("Action cannot be None")
        if not decision_result:
            raise ValueError("Decision result cannot be empty or None")

        # Safely extract action properties
        action_id = self._get_action_attribute(action, "id")
        if action_id is None:
            raise ValueError("Action must have a valid identifier 'id'")
        action_id_str = str(action_id)

        agent_name = str(self._get_action_attribute(action, "agent_name", "SYSTEM"))
        submitted_by = self._get_action_attribute(action, "submitted_by")
        requested_by = str(submitted_by) if submitted_by is not None else agent_name

        # Create confirmation record
        conf_id = uuid.uuid4()
        conf_record = {
            "confirmation_id": conf_id,
            "action_id": action_id_str,
            "status": "PENDING",
            "requested_by": requested_by,
            "approved_by": None,
            "rejected_by": None,
            "decision": decision_result.get("decision", "USER_CONFIRMATION"),
            "reason": decision_result.get("reason", "Awaiting user confirmation"),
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

        # Store in-memory
        _confirmations_db[conf_id] = conf_record

        # Log decision created in AuditService
        try:
            self.audit_service.log_decision(
                action=action,
                decision_result={
                    **decision_result,
                    "decision": "PENDING",
                    "reason": f"Confirmation workflow initiated. Reason: {conf_record['reason']}",
                },
                reviewer=None,
                review_status="PENDING",
            )
        except Exception as e:
            logger.error("Audit logging failed during confirmation creation: %s", e, exc_info=True)

        logger.info("Created confirmation request %s for action %s.", conf_id, action_id_str)
        return conf_record

    def approve_confirmation(self, confirmation_id: Any, approved_by: str) -> Dict[str, Any]:
        """Approve a pending confirmation request.

        Args:
            confirmation_id: The UUID or string identifier of the confirmation.
            approved_by: The name/identifier of the user approving the action.

        Returns:
            The updated confirmation details dictionary.

        Raises:
            ValueError: If confirmation is not found, already completed, or inputs are invalid.
        """
        conf_uuid = self._coerce_uuid(confirmation_id)
        if not conf_uuid or conf_uuid not in _confirmations_db:
            raise ValueError(f"Confirmation not found for ID: {confirmation_id}")

        if not approved_by or not isinstance(approved_by, str) or not approved_by.strip():
            raise ValueError("Approved by must be a non-empty string")

        conf = _confirmations_db[conf_uuid]

        if conf["status"] != "PENDING":
            raise ValueError(
                f"Confirmation is already completed with status: {conf['status']} and cannot be modified"
            )

        # Update record status
        conf["status"] = "APPROVED"
        conf["approved_by"] = approved_by.strip()
        conf["completed_at"] = datetime.utcnow()

        # Integrate with AuditService
        try:
            action = self._retrieve_or_mock_action(conf)
            self.audit_service.log_decision(
                action=action,
                decision_result={
                    "risk_score": conf.get("risk_score"),
                    "risk_level": conf.get("risk_level"),
                    "recommendation": conf.get("recommendation"),
                    "decision": "APPROVED",
                    "policy_used": conf.get("policy_used"),
                    "factor_breakdown": conf.get("factor_breakdown"),
                    "reason": f"Confirmation approved by {approved_by}.",
                },
                reviewer=approved_by,
                review_status="APPROVED",
            )
        except Exception as e:
            logger.error("Audit logging failed during confirmation approval: %s", e, exc_info=True)

        logger.info("Confirmation request %s approved by %s.", conf_uuid, approved_by)
        return conf

    def reject_confirmation(
        self, confirmation_id: Any, rejected_by: str, reason: Optional[str] = None
    ) -> Dict[str, Any]:
        """Reject a pending confirmation request.

        Args:
            confirmation_id: The UUID or string identifier of the confirmation.
            rejected_by: The name/identifier of the user rejecting the action.
            reason: The rejection reason.

        Returns:
            The updated confirmation details dictionary.

        Raises:
            ValueError: If confirmation is not found, already completed, or inputs are invalid.
        """
        conf_uuid = self._coerce_uuid(confirmation_id)
        if not conf_uuid or conf_uuid not in _confirmations_db:
            raise ValueError(f"Confirmation not found for ID: {confirmation_id}")

        if not rejected_by or not isinstance(rejected_by, str) or not rejected_by.strip():
            raise ValueError("Rejected by must be a non-empty string")

        conf = _confirmations_db[conf_uuid]

        if conf["status"] != "PENDING":
            raise ValueError(
                f"Confirmation is already completed with status: {conf['status']} and cannot be modified"
            )

        # Update record status
        conf["status"] = "REJECTED"
        conf["rejected_by"] = rejected_by.strip()
        conf["completed_at"] = datetime.utcnow()
        if reason:
            conf["reason"] = reason

        # Integrate with AuditService
        try:
            action = self._retrieve_or_mock_action(conf)
            self.audit_service.log_decision(
                action=action,
                decision_result={
                    "risk_score": conf.get("risk_score"),
                    "risk_level": conf.get("risk_level"),
                    "recommendation": conf.get("recommendation"),
                    "decision": "REJECTED",
                    "policy_used": conf.get("policy_used"),
                    "factor_breakdown": conf.get("factor_breakdown"),
                    "reason": f"Confirmation rejected by {rejected_by}. Reason: {reason or 'No reason provided.'}",
                },
                reviewer=rejected_by,
                review_status="REJECTED",
            )
        except Exception as e:
            logger.error("Audit logging failed during confirmation rejection: %s", e, exc_info=True)

        logger.info("Confirmation request %s rejected by %s.", conf_uuid, rejected_by)
        return conf

    def get_confirmation(self, confirmation_id: Any) -> Dict[str, Any]:
        """Retrieve a confirmation request by its ID.

        Args:
            confirmation_id: The UUID or string identifier.

        Returns:
            The confirmation details dictionary.

        Raises:
            ValueError: If the confirmation is not found.
        """
        conf_uuid = self._coerce_uuid(confirmation_id)
        if not conf_uuid or conf_uuid not in _confirmations_db:
            raise ValueError(f"Confirmation not found for ID: {confirmation_id}")
        return _confirmations_db[conf_uuid]

    def list_pending_confirmations(self) -> List[Dict[str, Any]]:
        """List all confirmations that are currently pending.

        Returns:
            A list of pending confirmation dictionaries.
        """
        return [c for c in _confirmations_db.values() if c["status"] == "PENDING"]

    def list_completed_confirmations(self) -> List[Dict[str, Any]]:
        """List all confirmations that have been completed (approved or rejected).

        Returns:
            A list of completed confirmation dictionaries.
        """
        return [c for c in _confirmations_db.values() if c["status"] in ("APPROVED", "REJECTED")]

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

    def _retrieve_or_mock_action(self, conf: Dict[str, Any]) -> Any:
        """Helper to load the action from the database or construct a mock if not persisted."""
        action = None
        if self.session is not None:
            try:
                action = self.session.get(Action, conf["action_id"])
            except Exception:
                pass
        if action is None:
            action = {
                "id": conf["action_id"],
                "agent_name": conf.get("agent_name", "SYSTEM"),
                "status": conf["status"],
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
