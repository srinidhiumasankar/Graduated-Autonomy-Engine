"""
ExecutionService — Execution Workflow Orchestrator.

Orchestrates the complete graduated-autonomy workflow by composing the existing,
independently-tested services.  No business logic lives here; every decision,
confirmation, review, and audit operation is delegated to the appropriate service.

Workflow:
    Action Submitted
          │
          ▼
    RiskScoringService  ←─ via DecisionEngine
          │
          ▼
     DecisionEngine
          │
    ┌─────┼──────┐
    │     │      │
    ▼     ▼      ▼
  LOW  MEDIUM  HIGH
  Auto  Conf   Review
    │     │      │
    └──┬──┘      │
       │         │
       ▼         ▼
    Execute   Await reviewer
       │         │
       └────┬────┘
            ▼
       AuditService
"""

from datetime import datetime
from typing import Any, Dict, Optional

from app.core.logging import get_logger
from app.services.audit_service import AuditService
from app.services.confirmation_service import ConfirmationService
from app.services.decision_engine import DecisionEngine
from app.services.human_review_service import HumanReviewService

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Module-level in-memory store for execution records.
# Keyed by action_id (str) → execution result dict.
#
# A dedicated database model is not introduced here because execution records
# are transient workflow state (not a first-class domain entity) and the
# existing AuditLog table already provides the durable, queryable history.
# ConfirmationService and HumanReviewService use the same in-memory pattern.
# ---------------------------------------------------------------------------
_executions_db: Dict[str, Dict[str, Any]] = {}


class ExecutionService:
    """Orchestrates the full graduated-autonomy execution workflow.

    Responsibilities:
    - Accept a submitted action and drive it through risk scoring, decision
      making, and the appropriate approval pathway.
    - Simulate execution (no real external calls) and return a structured result.
    - Emit structured audit events at every significant workflow transition.

    This class **only** orchestrates; every piece of business logic stays inside
    the service it belongs to.
    """

    def __init__(
        self,
        session: Any = None,
        decision_engine: Optional[DecisionEngine] = None,
        confirmation_service: Optional[ConfirmationService] = None,
        human_review_service: Optional[HumanReviewService] = None,
        audit_service: Optional[AuditService] = None,
    ) -> None:
        """Initialise the Execution Service.

        Args:
            session: Optional SQLAlchemy database session passed through to
                     services that need persistence.
            decision_engine: Optional pre-built DecisionEngine instance.
            confirmation_service: Optional pre-built ConfirmationService instance.
            human_review_service: Optional pre-built HumanReviewService instance.
            audit_service: Optional pre-built AuditService instance.  When
                           omitted a new instance is created and shared across
                           all child services so in-memory logs are consistent.
        """
        self.session = session

        # Share a single AuditService instance across all child services so
        # that in-memory log entries are consolidated in one place.
        self.audit_service = audit_service or AuditService(session)

        self.decision_engine = decision_engine or DecisionEngine()
        self.confirmation_service = confirmation_service or ConfirmationService(
            session=session,
            audit_service=self.audit_service,
        )
        self.human_review_service = human_review_service or HumanReviewService(
            session=session,
            audit_service=self.audit_service,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def execute_action(self, action: Any) -> Dict[str, Any]:
        """Submit an action and drive it through the complete execution workflow.

        The method evaluates the action's risk using the DecisionEngine and
        immediately:
        - Executes LOW-risk actions autonomously.
        - Creates a confirmation request for MEDIUM-risk actions and returns
          the pending record (caller must later call ``process_confirmation``).
        - Submits HIGH-risk actions for human review and returns the pending
          record (caller must later call ``process_review``).

        Args:
            action: The action object, SQLAlchemy model, Pydantic schema, or
                    dict to evaluate and execute.

        Returns:
            A dict describing the workflow result.  For LOW-risk actions this
            is the final execution result.  For MEDIUM/HIGH-risk actions it
            contains the pending confirmation/review record plus workflow
            metadata.

        Raises:
            ValueError: If the action payload is invalid or missing an ``id``.
        """
        action_id = self._get_attr(action, "id")
        if action_id is None:
            raise ValueError("Action must have a valid 'id' attribute.")
        action_id_str = str(action_id)

        # 1. Log: Action Submitted
        self._audit(
            action=action,
            decision="ACTION_SUBMITTED",
            reason=f"Action {action_id_str} has been submitted to the execution workflow.",
        )

        # 2. Risk scoring + decision via DecisionEngine
        decision_result = self.decision_engine.evaluate(action)

        risk_score = decision_result["risk_score"]
        risk_level = decision_result["risk_level"]
        decision = decision_result["decision"]

        # 3. Log: Risk Calculated
        self._audit(
            action=action,
            decision="RISK_CALCULATED",
            reason=(
                f"Risk score calculated: {risk_score} ({risk_level}). "
                f"Policy recommendation: {decision_result['recommendation']}."
            ),
            meta_extra={
                "risk_score": risk_score,
                "risk_level": risk_level,
                "factor_breakdown": decision_result.get("factor_breakdown"),
                "policy_used": decision_result.get("policy_used"),
            },
        )

        # 4. Log: Decision Generated
        self._audit(
            action=action,
            decision="DECISION_GENERATED",
            reason=decision_result.get("reason", ""),
            meta_extra={"decision": decision},
        )

        # 5. Route by decision
        if decision == "AUTONOMOUS_EXECUTION":
            return self._handle_low_risk(action, decision_result)

        if decision == "USER_CONFIRMATION":
            return self._handle_medium_risk(action, decision_result)

        if decision == "HUMAN_REVIEW":
            return self._handle_high_risk(action, decision_result)

        # Unknown decision — treat as cancellation to be safe.
        logger.error(
            "Unrecognised decision '%s' for action %s. Cancelling.",
            decision,
            action_id_str,
        )
        return self._build_cancelled_result(
            action_id=action_id_str,
            reason=f"Unrecognised decision: {decision}.",
        )

    def process_confirmation(
        self,
        confirmation_id: Any,
        approved: bool,
        actor: str,
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Process a user's confirmation decision for a MEDIUM-risk action.

        Args:
            confirmation_id: UUID (or string) of the pending confirmation.
            approved: ``True`` to approve; ``False`` to reject.
            actor: Name / identifier of the user making the decision.
            reason: Optional rejection reason (ignored when approving).

        Returns:
            Execution result dict (``status`` is ``"EXECUTED"`` or
            ``"CANCELLED"``).

        Raises:
            ValueError: Forwarded from ConfirmationService when the
                        confirmation is not found or already completed.
        """
        if approved:
            conf = self.confirmation_service.approve_confirmation(
                confirmation_id=confirmation_id,
                approved_by=actor,
            )
            action_id = conf["action_id"]

            # Log: Confirmation Approved
            mock_action = self._build_action_context(conf)
            self._audit(
                action=mock_action,
                decision="CONFIRMATION_APPROVED",
                reason=f"Confirmation approved by '{actor}'.",
            )

            res = self._simulate_execution(
                action_id=action_id,
                actor=actor,
                action_context=mock_action,
            )
            res["confirmation_id"] = str(confirmation_id)
            return res
        else:
            conf = self.confirmation_service.reject_confirmation(
                confirmation_id=confirmation_id,
                rejected_by=actor,
                reason=reason or "User rejected the confirmation request.",
            )
            action_id = conf["action_id"]

            # Log: Confirmation Rejected
            mock_action = self._build_action_context(conf)
            self._audit(
                action=mock_action,
                decision="CONFIRMATION_REJECTED",
                reason=f"Confirmation rejected by '{actor}'. Reason: {reason or 'None'}.",
            )

            result = self._build_cancelled_result(
                action_id=action_id,
                reason=conf.get("reason", "User rejected the confirmation."),
            )
            self._audit(
                action=mock_action,
                decision="EXECUTION_CANCELLED",
                reason=result["reason"],
            )
            self._update_action_status_db(action_id, "CANCELLED")
            result["confirmation_id"] = str(confirmation_id)
            return result

    def process_review(
        self,
        review_id: Any,
        reviewer_name: str,
        approved: bool,
        comments: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Process a reviewer's decision for a HIGH-risk action.

        The reviewer must already be assigned (via ``assign_reviewer``).

        Args:
            review_id: UUID (or string) of the pending review.
            reviewer_name: Name / identifier of the assigned reviewer.
            approved: ``True`` to approve; ``False`` to reject.
            comments: Optional reviewer comments.

        Returns:
            Execution result dict (``status`` is ``"EXECUTED"`` or
            ``"CANCELLED"``).

        Raises:
            ValueError: Forwarded from HumanReviewService when the review is
                        not found, not assigned, or already completed.
        """
        if approved:
            review = self.human_review_service.approve_review(
                review_id=review_id,
                reviewer_name=reviewer_name,
                comments=comments,
            )
            action_id = review["action_id"]

            # Log: Review Approved
            mock_action = self._build_action_context(review)
            self._audit(
                action=mock_action,
                decision="REVIEW_APPROVED",
                reason=f"Review approved by '{reviewer_name}'.",
                reviewer=reviewer_name,
            )

            return self._simulate_execution(
                action_id=action_id,
                actor=reviewer_name,
                action_context=mock_action,
            )
        else:
            review = self.human_review_service.reject_review(
                review_id=review_id,
                reviewer_name=reviewer_name,
                comments=comments,
            )
            action_id = review["action_id"]

            # Log: Review Rejected
            mock_action = self._build_action_context(review)
            self._audit(
                action=mock_action,
                decision="REVIEW_REJECTED",
                reason=f"Review rejected by '{reviewer_name}'. Comments: {comments or 'None'}.",
                reviewer=reviewer_name,
            )

            result = self._build_cancelled_result(
                action_id=action_id,
                reason=review.get("comments") or "Reviewer rejected the action.",
            )
            self._audit(
                action=mock_action,
                decision="EXECUTION_CANCELLED",
                reason=result["reason"],
                reviewer=reviewer_name,
            )
            self._update_action_status_db(action_id, "CANCELLED")
            return result

    def assign_reviewer(self, review_id: Any, reviewer_name: str) -> Dict[str, Any]:
        """Assign a reviewer to a pending HIGH-risk review request.

        Delegates directly to HumanReviewService and logs the assignment event.

        Args:
            review_id: UUID (or string) of the pending review.
            reviewer_name: Name / identifier of the reviewer to assign.

        Returns:
            Updated review record dict.

        Raises:
            ValueError: Forwarded from HumanReviewService.
        """
        review = self.human_review_service.assign_reviewer(
            review_id=review_id,
            reviewer_name=reviewer_name,
        )

        # Log: Reviewer Assigned
        mock_action = self._build_action_context(review)
        self._audit(
            action=mock_action,
            decision="REVIEWER_ASSIGNED",
            reason=f"Reviewer '{reviewer_name}' assigned to review {review_id}.",
            reviewer=reviewer_name,
        )
        return review

    def get_execution_status(self, action_id: Any) -> Dict[str, Any]:
        """Return the current execution state for a given action.

        Checks the in-memory execution store first, then queries the
        ConfirmationService and HumanReviewService for any pending workflow.

        Args:
            action_id: UUID or string identifier of the action.

        Returns:
            A dict with ``action_id``, ``workflow_status``, and relevant
            workflow detail.
        """
        action_id_str = str(action_id)

        # 1. Completed execution record
        if action_id_str in _executions_db:
            record = _executions_db[action_id_str]
            return {
                "action_id": action_id_str,
                "workflow_status": record.get("status", "UNKNOWN"),
                "execution_result": record,
            }

        # 2. Pending confirmation
        pending_conf = [
            c
            for c in self.confirmation_service.list_pending_confirmations()
            if str(c.get("action_id")) == action_id_str
        ]
        if pending_conf:
            conf = pending_conf[0]
            return {
                "action_id": action_id_str,
                "workflow_status": f"AWAITING_CONFIRMATION ({conf['status']})",
                "confirmation_id": str(conf.get("confirmation_id", "")),
                "confirmation": conf,
            }

        # 3. Completed confirmation (approved/rejected but no execution record)
        completed_conf = [
            c
            for c in self.confirmation_service.list_completed_confirmations()
            if str(c.get("action_id")) == action_id_str
        ]
        if completed_conf:
            conf = completed_conf[-1]
            return {
                "action_id": action_id_str,
                "workflow_status": f"CONFIRMATION_{conf['status']}",
                "confirmation_id": str(conf.get("confirmation_id", "")),
                "confirmation": conf,
            }

        # 4. Pending review
        pending_rev = [
            r
            for r in self.human_review_service.list_pending_reviews()
            if str(r.get("action_id")) == action_id_str
        ]
        if pending_rev:
            rev = pending_rev[0]
            return {
                "action_id": action_id_str,
                "workflow_status": f"AWAITING_REVIEW ({rev['status']})",
                "review_id": str(rev.get("review_id", "")),
                "review": rev,
            }

        # 5. Completed review
        completed_rev = [
            r
            for r in self.human_review_service.list_completed_reviews()
            if str(r.get("action_id")) == action_id_str
        ]
        if completed_rev:
            rev = completed_rev[-1]
            return {
                "action_id": action_id_str,
                "workflow_status": f"REVIEW_{rev['status']}",
                "review_id": str(rev.get("review_id", "")),
                "review": rev,
            }

        return {
            "action_id": action_id_str,
            "workflow_status": "NOT_FOUND",
            "detail": "No execution record or pending workflow found for this action.",
        }

    # ------------------------------------------------------------------
    # Private helpers — risk-level routing
    # ------------------------------------------------------------------

    def _handle_low_risk(
        self, action: Any, decision_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle the LOW-risk autonomous-execution path."""
        # _simulate_execution emits EXECUTION_STARTED and EXECUTION_COMPLETED.
        return self._simulate_execution(
            action_id=str(self._get_attr(action, "id")),
            actor=str(self._get_attr(action, "agent_name", "SYSTEM")),
            action_context=action,
        )

    def _handle_medium_risk(
        self, action: Any, decision_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle the MEDIUM-risk user-confirmation path."""
        action_id = str(self._get_attr(action, "id"))

        # Delegate to ConfirmationService (it internally logs to AuditService).
        conf = self.confirmation_service.create_confirmation(
            action=action,
            decision_result=decision_result,
        )

        # Log: Confirmation Created
        self._audit(
            action=action,
            decision="CONFIRMATION_CREATED",
            reason=(
                f"MEDIUM risk action {action_id} requires user confirmation. "
                f"Confirmation ID: {conf['confirmation_id']}."
            ),
        )

        self._update_action_status_db(action_id, "AWAITING_CONFIRMATION")

        return {
            "action_id": action_id,
            "workflow_status": "AWAITING_CONFIRMATION",
            "risk_score": decision_result["risk_score"],
            "risk_level": decision_result["risk_level"],
            "decision": decision_result["decision"],
            "confirmation_id": str(conf["confirmation_id"]),
            "confirmation": conf,
            "message": (
                "Action requires user confirmation before execution. "
                "Call process_confirmation() with the confirmation_id."
            ),
        }

    def _handle_high_risk(
        self, action: Any, decision_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handle the HIGH-risk human-review path."""
        action_id = str(self._get_attr(action, "id"))

        # Delegate to HumanReviewService (it internally logs to AuditService).
        review = self.human_review_service.submit_for_review(
            action=action,
            decision_result=decision_result,
        )

        # Log: Review Submitted
        self._audit(
            action=action,
            decision="REVIEW_SUBMITTED",
            reason=(
                f"HIGH risk action {action_id} submitted for human review. "
                f"Review ID: {review['review_id']}."
            ),
        )

        self._update_action_status_db(action_id, "AWAITING_REVIEW")

        return {
            "action_id": action_id,
            "workflow_status": "AWAITING_REVIEW",
            "risk_score": decision_result["risk_score"],
            "risk_level": decision_result["risk_level"],
            "decision": decision_result["decision"],
            "review_id": str(review["review_id"]),
            "review": review,
            "message": (
                "Action requires human review before execution. "
                "Assign a reviewer with assign_reviewer(), then call process_review()."
            ),
        }

    # ------------------------------------------------------------------
    # Private helpers — execution simulation
    # ------------------------------------------------------------------

    def _simulate_execution(
        self,
        action_id: str,
        actor: str,
        action_context: Any = None,
    ) -> Dict[str, Any]:
        """Simulate action execution without calling any real external API.

        Produces a structured execution result, persists it to the module-level
        ``_executions_db`` for later status queries, and emits the required
        EXECUTION_STARTED and EXECUTION_COMPLETED audit events.

        Args:
            action_id: String action identifier.
            actor: The agent name or user who triggered execution.
            action_context: Optional action object or dict used to enrich audit
                            entries.  Falls back to a minimal mock when absent.

        Returns:
            Execution result dict with ``status == "EXECUTED"``.
        """
        executed_at = datetime.utcnow()
        result: Dict[str, Any] = {
            "action_id": action_id,
            "status": "EXECUTED",
            "execution_message": (
                f"Action {action_id} successfully executed by '{actor}' "
                f"at {executed_at.isoformat()}Z (simulated)."
            ),
            "executed_by": actor,
            "executed_at": executed_at.isoformat(),
        }

        if action_context:
            result["decision"] = self._get_attr(action_context, "decision")
            result["risk_score"] = self._get_attr(action_context, "risk_score")
            result["risk_level"] = self._get_attr(action_context, "risk_level")
            result["recommendation"] = self._get_attr(action_context, "recommendation")
            result["policy_used"] = self._get_attr(action_context, "policy_used")
            result["factor_breakdown"] = self._get_attr(action_context, "factor_breakdown")

        _executions_db[action_id] = result
        self._update_action_status_db(action_id, "EXECUTED")

        # Use the provided action object for audit context, or build a minimal
        # stub from the action_id so AuditService always has a valid 'id'.
        audit_subject = action_context or {"id": action_id, "agent_name": actor, "status": "PENDING"}

        self._audit(
            action=audit_subject,
            decision="EXECUTION_STARTED",
            reason=f"Simulated execution started for action {action_id} by '{actor}'.",
        )
        self._audit(
            action=audit_subject,
            decision="EXECUTION_COMPLETED",
            reason=result["execution_message"],
        )

        logger.info(
            "Simulated execution completed for action %s by '%s'.", action_id, actor
        )
        return result

    # ------------------------------------------------------------------
    # Private helpers — audit logging facade
    # ------------------------------------------------------------------

    def _audit(
        self,
        action: Any,
        decision: str,
        reason: str,
        reviewer: Optional[str] = None,
        review_status: Optional[str] = None,
        meta_extra: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Emit a structured audit log entry via AuditService.

        Args:
            action: The action object or mock dict.
            decision: The event / decision label (e.g. ``"EXECUTION_STARTED"``).
            reason: Human-readable description of the event.
            reviewer: Optional reviewer name.
            review_status: Optional review status string.
            meta_extra: Additional key-value pairs to merge into the audit
                        ``meta`` payload.
        """
        # Merge meta_extra first so the event-label keys ('decision', 'reason')
        # are always set last and can never be overwritten by caller-supplied data.
        decision_result: Dict[str, Any] = dict(meta_extra) if meta_extra else {}
        decision_result["decision"] = decision
        decision_result["reason"] = reason

        try:
            self.audit_service.log_decision(
                action=action,
                decision_result=decision_result,
                reviewer=reviewer,
                review_status=review_status,
            )
        except Exception as exc:
            logger.error(
                "ExecutionService: audit logging failed for event '%s': %s",
                decision,
                exc,
                exc_info=True,
            )

    # ------------------------------------------------------------------
    # Private helpers — misc
    # ------------------------------------------------------------------

    @staticmethod
    def _build_cancelled_result(action_id: str, reason: str) -> Dict[str, Any]:
        """Construct a standardised cancellation result dict."""
        cancelled_at = datetime.utcnow()
        result: Dict[str, Any] = {
            "action_id": action_id,
            "status": "CANCELLED",
            "reason": reason,
            "cancelled_at": cancelled_at.isoformat(),
        }
        _executions_db[action_id] = result
        return result

    @staticmethod
    def _build_action_context(record: Dict[str, Any]) -> Dict[str, Any]:
        """Build a minimal action-like dict from a confirmation or review record."""
        return {
            "id": record.get("action_id", ""),
            "agent_name": record.get("agent_name", "SYSTEM"),
            "status": record.get("status", "UNKNOWN"),
            "decision": record.get("decision"),
            "risk_score": record.get("risk_score"),
            "risk_level": record.get("risk_level"),
            "recommendation": record.get("recommendation"),
            "policy_used": record.get("policy_used"),
            "factor_breakdown": record.get("factor_breakdown"),
        }

    @staticmethod
    def _get_attr(obj: Any, attr: str, default: Any = None) -> Any:
        """Safely extract an attribute from any object type."""
        if isinstance(obj, dict):
            return obj.get(attr, default)
        if hasattr(obj, "model_dump"):
            try:
                return obj.model_dump().get(attr, default)
            except Exception:
                pass
        return getattr(obj, attr, default)

    def _update_action_status_db(self, action_id: str, status: str) -> None:
        """Update the Action status in the database if session is active."""
        if self.session:
            try:
                from app.models.action import Action
                db_action = self.session.get(Action, action_id)
                if db_action:
                    db_action.status = status
                    self.session.commit()
                    logger.info("Updated database Action %s status to %s.", action_id, status)
            except Exception as e:
                logger.error("Failed to update database Action %s status to %s: %s", action_id, status, e, exc_info=True)
                try:
                    self.session.rollback()
                except Exception:
                    pass
