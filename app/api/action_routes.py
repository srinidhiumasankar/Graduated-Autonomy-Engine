from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.action import ActionCreate, ActionResponse, ActionUpdate
from app.services.action_service import ActionService

router = APIRouter(
    prefix="/actions",
    tags=["Actions"],
)


@router.post(
    "",
    response_model=ActionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Action",
)
def create_action(
    action_create: ActionCreate,
    db: Session = Depends(get_db),
) -> ActionResponse:
    """Create a new Action and return its full representation."""
    service = ActionService(db)
    action = service.create_action(action_create)
    return ActionResponse.model_validate(action)


@router.get(
    "",
    response_model=list[ActionResponse],
    summary="List all Actions",
)
def get_all_actions(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
) -> list[ActionResponse]:
    """Return a paginated list of Actions ordered by recency."""
    service = ActionService(db)
    actions = service.get_all_actions(skip=skip, limit=limit)
    return [ActionResponse.model_validate(action) for action in actions]


@router.get(
    "/{action_id}",
    response_model=ActionResponse,
    summary="Retrieve an Action by ID",
)
def get_action(
    action_id: UUID,
    db: Session = Depends(get_db),
) -> ActionResponse:
    """Return a single Action identified by its UUID."""
    service = ActionService(db)
    action = service.get_action(action_id)
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Action not found",
        )
    return ActionResponse.model_validate(action)


@router.put(
    "/{action_id}",
    response_model=ActionResponse,
    summary="Update an existing Action",
)
def update_action(
    action_id: UUID,
    action_update: ActionUpdate,
    db: Session = Depends(get_db),
) -> ActionResponse:
    """Apply partial updates to an existing Action identified by its UUID."""
    service = ActionService(db)
    action = service.update_action(action_id, action_update)
    if action is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Action not found",
        )
    return ActionResponse.model_validate(action)


@router.delete(
    "/{action_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an Action",
)
def delete_action(
    action_id: UUID,
    db: Session = Depends(get_db),
) -> None:
    """Delete an Action by its UUID; returns 204 on success."""
    service = ActionService(db)
    deleted = service.delete_action(action_id)
    if deleted is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Action not found",
        )
    return None
