"""
Execution Workflow REST API — Phase 7.5.

Exposes the ExecutionService over HTTP endpoints.  All orchestration logic
lives inside ExecutionService; these routes are thin HTTP adapters.

Endpoints:
    POST   /execution/actions/{action_id}/execute     — submit action to workflow
    POST   /execution/confirmations/{id}/approve      — approve MEDIUM-risk action
    POST   /execution/confirmations/{id}/reject       — reject MEDIUM-risk action
    POST   /execution/reviews/{id}/assign             — assign reviewer to HIGH-risk action
    POST   /execution/reviews/{id}/approve            — reviewer approves HIGH-risk action
    POST   /execution/reviews/{id}/reject             — reviewer rejects HIGH-risk action
    GET    /execution/actions/{action_id}/status      — poll workflow status
"""

from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Path, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.action_service import ActionService
from app.services.execution_service import ExecutionService

router = APIRouter(
    prefix="/execution",
    tags=["Execution Workflow"],
)


# ---------------------------------------------------------------------------
# Request / response schemas (local to this module — no external coupling)
# ---------------------------------------------------------------------------


class ConfirmationDecisionRequest(BaseModel):
    """Payload for approving or rejecting a confirmation."""

    actor: str = Field(..., min_length=1, description="Name of the user making the decision.")
    reason: Optional[str] = Field(default=None, description="Rejection reason (optional).")


class ReviewDecisionRequest(BaseModel):
    """Payload for approving or rejecting a human review."""

    reviewer_name: str = Field(..., min_length=1, description="Name of the assigned reviewer.")
    comments: Optional[str] = Field(default=None, description="Optional reviewer comments.")


class AssignReviewerRequest(BaseModel):
    """Payload for assigning a reviewer to a review."""

    reviewer_name: str = Field(..., min_length=1, description="Name of the reviewer to assign.")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _get_execution_service(db: Session = Depends(get_db)) -> ExecutionService:
    """FastAPI dependency that returns a ready ExecutionService with a DB session."""
    return ExecutionService(session=db)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/actions/{action_id}/execute",
    status_code=status.HTTP_200_OK,
    summary="Submit Action to Execution Workflow",
    response_description=(
        "Execution result for LOW-risk, or pending workflow record for MEDIUM/HIGH-risk."
    ),
)
def execute_action(
    action_id: UUID = Path(..., description="UUID of the persisted action to execute."),
    db: Session = Depends(get_db),
    svc: ExecutionService = Depends(_get_execution_service),
) -> Dict[str, Any]:
    """Load the action from the database and submit it through the graduated-autonomy
    execution workflow.

    - **LOW risk**: executed autonomously and the result is returned immediately.
    - **MEDIUM risk**: a confirmation is created; caller must approve/reject via
      the confirmation endpoints.
    - **HIGH risk**: a human review is created; caller must assign a reviewer and
      then approve/reject via the review endpoints.
    """
    action_svc = ActionService(db)
    action = action_svc.get_action(action_id)
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Action '{action_id}' not found.",
        )

    try:
        result = svc.execute_action(action)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Execution workflow error: {exc}",
        )

    return result


@router.post(
    "/confirmations/{confirmation_id}/approve",
    status_code=status.HTTP_200_OK,
    summary="Approve a Pending Confirmation",
    response_description="Execution result after approval.",
)
def approve_confirmation(
    confirmation_id: str = Path(..., description="UUID of the pending confirmation."),
    body: ConfirmationDecisionRequest = Body(...),
    svc: ExecutionService = Depends(_get_execution_service),
) -> Dict[str, Any]:
    """Approve a MEDIUM-risk action confirmation, triggering simulated execution."""
    try:
        result = svc.process_confirmation(
            confirmation_id=confirmation_id,
            approved=True,
            actor=body.actor,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Confirmation approval error: {exc}",
        )
    return result


@router.post(
    "/confirmations/{confirmation_id}/reject",
    status_code=status.HTTP_200_OK,
    summary="Reject a Pending Confirmation",
    response_description="Cancellation result after rejection.",
)
def reject_confirmation(
    confirmation_id: str = Path(..., description="UUID of the pending confirmation."),
    body: ConfirmationDecisionRequest = Body(...),
    svc: ExecutionService = Depends(_get_execution_service),
) -> Dict[str, Any]:
    """Reject a MEDIUM-risk action confirmation, cancelling execution."""
    try:
        result = svc.process_confirmation(
            confirmation_id=confirmation_id,
            approved=False,
            actor=body.actor,
            reason=body.reason,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Confirmation rejection error: {exc}",
        )
    return result


@router.post(
    "/reviews/{review_id}/assign",
    status_code=status.HTTP_200_OK,
    summary="Assign a Reviewer to a Pending Review",
    response_description="Updated review record with assigned reviewer.",
)
def assign_reviewer(
    review_id: str = Path(..., description="UUID of the pending human review."),
    body: AssignReviewerRequest = Body(...),
    svc: ExecutionService = Depends(_get_execution_service),
) -> Dict[str, Any]:
    """Assign a human reviewer to a HIGH-risk action review request."""
    try:
        result = svc.assign_reviewer(
            review_id=review_id,
            reviewer_name=body.reviewer_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Reviewer assignment error: {exc}",
        )
    return result


@router.post(
    "/reviews/{review_id}/approve",
    status_code=status.HTTP_200_OK,
    summary="Reviewer Approves a High-Risk Action",
    response_description="Execution result after review approval.",
)
def approve_review(
    review_id: str = Path(..., description="UUID of the assigned human review."),
    body: ReviewDecisionRequest = Body(...),
    svc: ExecutionService = Depends(_get_execution_service),
) -> Dict[str, Any]:
    """Approve a HIGH-risk action review, triggering simulated execution."""
    try:
        result = svc.process_review(
            review_id=review_id,
            reviewer_name=body.reviewer_name,
            approved=True,
            comments=body.comments,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Review approval error: {exc}",
        )
    return result


@router.post(
    "/reviews/{review_id}/reject",
    status_code=status.HTTP_200_OK,
    summary="Reviewer Rejects a High-Risk Action",
    response_description="Cancellation result after review rejection.",
)
def reject_review(
    review_id: str = Path(..., description="UUID of the assigned human review."),
    body: ReviewDecisionRequest = Body(...),
    svc: ExecutionService = Depends(_get_execution_service),
) -> Dict[str, Any]:
    """Reject a HIGH-risk action review, cancelling execution."""
    try:
        result = svc.process_review(
            review_id=review_id,
            reviewer_name=body.reviewer_name,
            approved=False,
            comments=body.comments,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Review rejection error: {exc}",
        )
    return result


@router.get(
    "/actions/{action_id}/status",
    status_code=status.HTTP_200_OK,
    summary="Get Execution Workflow Status",
    response_description="Current workflow status for the action.",
)
def get_execution_status(
    action_id: str = Path(..., description="UUID of the action to check."),
    svc: ExecutionService = Depends(_get_execution_service),
) -> Dict[str, Any]:
    """Return the current workflow status for a given action ID.

    Checks completed executions, pending/completed confirmations, and
    pending/completed reviews in order, returning the first match.
    """
    return svc.get_execution_status(action_id)


@router.get(
    "/audit",
    status_code=status.HTTP_200_OK,
    summary="Get Audit Log Entries",
    response_description="A list of governance audit logs.",
)
def get_audit_logs(
    action_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    decision: Optional[str] = None,
    sort_order: str = "desc",
    limit: int = 50,
    skip: int = 0,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Query and return audit logs from the database, with optional filtering and sorting."""
    from app.models.audit_log import AuditLog
    from sqlalchemy import select, desc, asc

    stmt = select(AuditLog)
    if action_id:
        stmt = stmt.where(AuditLog.action_id == action_id)
    if status_filter:
        stmt = stmt.where(AuditLog.new_status == status_filter)

    if sort_order == "desc":
        stmt = stmt.order_by(desc(AuditLog.created_at))
    else:
        stmt = stmt.order_by(asc(AuditLog.created_at))

    results = db.scalars(stmt).all()

    out = []
    for log in results:
        meta_dict = log.meta or {}
        log_decision = meta_dict.get("decision")
        if decision and log_decision != decision:
            continue

        out.append({
            "id": log.id,
            "action_id": log.action_id,
            "event_type": log.event_type,
            "actor": log.actor,
            "previous_status": log.previous_status,
            "new_status": log.new_status,
            "message": log.message,
            "meta": log.meta,
            "created_at": log.created_at.isoformat() if log.created_at else None
        })

    return out[skip : skip + limit]

