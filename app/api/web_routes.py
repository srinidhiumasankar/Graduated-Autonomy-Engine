from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

router = APIRouter()

templates = Jinja2Templates(directory="app/templates")


@router.get(
    "/",
    response_class=HTMLResponse,
    summary="Render the AI Action Submission page",
)
def action_submission_page(request: Request) -> HTMLResponse:
    """Render the action submission page for browser clients."""
    return templates.TemplateResponse(
        "action_submission.html",
        {"request": request},
    )
