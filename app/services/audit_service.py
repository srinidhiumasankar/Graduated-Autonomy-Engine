from datetime import datetime
from typing import Any, Dict, List
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.core.logging import get_logger

logger = get_logger(__name__)


class AuditService:
    """Service layer for recording and querying governance audit logs.
    
    Supports both SQLAlchemy database persistence and an in-memory fallback cache
    for flexibility, testability, and resilient error recovery.
    """

    def __init__(self, session: Session | None = None) -> None:
        """Initialize the Audit Service.
        
        Args:
            session: Optional SQLAlchemy database Session.
        """
        self.session = session
        self._in_memory_logs: List[AuditLog] = []

    def log_decision(
        self,
        action: Any,
        decision_result: Dict[str, Any],
        reviewer: str | None = None,
        review_status: str | None = None,
    ) -> AuditLog | None:
        """Create and persist an audit log entry for a governance decision.
        
        Args:
            action: The action object, Pydantic schema, or dict that was evaluated.
            decision_result: The results dictionary returned by the DecisionEngine.
            reviewer: Optional name of a reviewer.
            review_status: Optional status of the review (e.g. APPROVED, REJECTED).
            
        Returns:
            The created AuditLog instance, or None if logging failed.
        """
        try:
            # 1. Safely extract action fields
            action_id = self._get_action_attribute(action, "id")
            if action_id is None:
                raise ValueError("Action does not have a valid identifier 'id'")
            action_id_str = str(action_id)

            actor = str(self._get_action_attribute(action, "agent_name", "SYSTEM"))
            previous_status = self._get_action_attribute(action, "status")
            previous_status_str = str(previous_status) if previous_status is not None else None

            # 2. Extract decision result details
            new_status = str(decision_result.get("decision", "UNKNOWN"))
            message = str(decision_result.get("reason", ""))
            
            meta_data = {
                "risk_score": decision_result.get("risk_score"),
                "risk_level": decision_result.get("risk_level"),
                "recommendation": decision_result.get("recommendation"),
                "final_decision": decision_result.get("decision"),
                "policy_used": decision_result.get("policy_used"),
                "factor_breakdown": decision_result.get("factor_breakdown"),
                "reviewer": reviewer,
                "review_status": review_status,
            }

            # 3. Create AuditLog database model instance
            audit_entry = AuditLog(
                action_id=action_id_str,
                event_type="GOVERNANCE_DECISION",
                actor=actor,
                previous_status=previous_status_str,
                new_status=new_status,
                message=message,
                meta=meta_data,
                created_at=datetime.utcnow()
            )

            # 4. Persist to database if Session is active
            if self.session is not None:
                try:
                    self.session.add(audit_entry)
                    self.session.commit()
                    self.session.refresh(audit_entry)
                    logger.info("Successfully persisted audit log entry for action %s.", action_id_str)
                    return audit_entry
                except Exception as db_err:
                    self.session.rollback()
                    logger.error(
                        "Database save failed for audit log (action_id: %s): %s. Falling back to memory storage.",
                        action_id_str,
                        db_err,
                        exc_info=True
                    )
                    # Fallback to in-memory logging upon DB failure
                    self._in_memory_logs.append(audit_entry)
                    return audit_entry
            else:
                # No active session; use in-memory fallback cache
                logger.warning(
                    "No database session provided. Logging audit entry for action %s in memory.",
                    action_id_str
                )
                self._in_memory_logs.append(audit_entry)
                return audit_entry

        except Exception as e:
            logger.error("Failed to log governance decision: %s", e, exc_info=True)
            return None

    def get_audit_history(self, action_id: UUID | str) -> List[AuditLog]:
        """Retrieve the list of audit log entries for a given action ID.
        
        Ordered from newest to oldest.
        
        Args:
            action_id: UUID or string identifier of the action.
            
        Returns:
            A list of matching AuditLog objects.
        """
        action_id_str = str(action_id)

        # 1. Query from Database
        if self.session is not None:
            try:
                statement = (
                    select(AuditLog)
                    .where(AuditLog.action_id == action_id_str)
                    .order_by(AuditLog.created_at.desc())
                )
                db_logs = list(self.session.scalars(statement).all())
                return db_logs
            except Exception as db_err:
                logger.error("Failed to query audit history from database: %s", db_err, exc_info=True)
                # Fallback to local memory logs if DB query fails
        
        # 2. Retrieve from Fallback In-Memory Cache
        mem_logs = [log for log in self._in_memory_logs if log.action_id == action_id_str]
        mem_logs.sort(key=lambda l: l.created_at, reverse=True)
        return mem_logs

    def get_latest_entry(self, action_id: UUID | str) -> AuditLog | None:
        """Retrieve the most recent audit log entry for a given action ID.
        
        Args:
            action_id: UUID or string identifier of the action.
            
        Returns:
            The latest AuditLog entry if found, otherwise None.
        """
        action_id_str = str(action_id)

        # 1. Query from Database
        if self.session is not None:
            try:
                statement = (
                    select(AuditLog)
                    .where(AuditLog.action_id == action_id_str)
                    .order_by(AuditLog.created_at.desc())
                    .limit(1)
                )
                return self.session.scalars(statement).first()
            except Exception as db_err:
                logger.error("Failed to query latest audit log from database: %s", db_err, exc_info=True)
                # Fallback to local memory logs if DB query fails

        # 2. Retrieve from Fallback In-Memory Cache
        mem_logs = [log for log in self._in_memory_logs if log.action_id == action_id_str]
        if not mem_logs:
            return None
        # Return newest matching entry
        return max(mem_logs, key=lambda l: l.created_at)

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
