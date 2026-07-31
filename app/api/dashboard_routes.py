"""
Dashboard HTML Routes — Phase 9.1 / 9.2.

Thin controllers that serve Jinja2 templates for browser clients.
No business logic lives here; all computation stays inside services.

Routes:
    GET /          → redirect to /dashboard
    GET /dashboard → main governance dashboard page
    GET /submit    → submit action form page
"""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

router = APIRouter(tags=["Dashboard"])

templates = Jinja2Templates(directory="app/templates")


@router.get(
    "/",
    response_class=RedirectResponse,
    summary="Redirect root to Dashboard",
    include_in_schema=False,
)
def redirect_root() -> RedirectResponse:
    """Redirect the bare root path to the dashboard."""
    return RedirectResponse(url="/dashboard", status_code=302)


@router.get(
    "/dashboard",
    response_class=HTMLResponse,
    summary="Render the Governance Dashboard",
)
def dashboard_page(request: Request) -> HTMLResponse:
    """Render the main AI Governance Dashboard for browser clients."""
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "active_page": "dashboard",
        },
    )


@router.get(
    "/submit",
    response_class=HTMLResponse,
    summary="Render the Submit Action page",
)
def submit_page(request: Request) -> HTMLResponse:
    """Render the AI Action Submission form for browser clients."""
    return templates.TemplateResponse(
        request,
        "action_submission.html",
        {
            "active_page": "submit",
        },
    )


@router.get(
    "/workflow",
    response_class=HTMLResponse,
    summary="Render the Decision Dashboard / Workflow page",
)
def workflow_page(request: Request) -> HTMLResponse:
    """Render the AI Decision Dashboard / Workflow page for browser clients."""
    return templates.TemplateResponse(
        request,
        "workflow.html",
        {
            "active_page": "workflow",
        },
    )


@router.get(
    "/confirmation",
    response_class=HTMLResponse,
    summary="Render the User Confirmation page",
)
def confirmation_page(request: Request) -> HTMLResponse:
    """Render the AI Action User Confirmation page for browser clients."""
    return templates.TemplateResponse(
        request,
        "confirmation.html",
        {
            "active_page": "workflow",
        },
    )


@router.get(
    "/review",
    response_class=HTMLResponse,
    summary="Render the Human Review page",
)
def review_page(request: Request) -> HTMLResponse:
    """Render the AI Action Human Review page for browser clients."""
    return templates.TemplateResponse(
        request,
        "review.html",
        {
            "active_page": "workflow",
        },
    )


@router.get(
    "/audit",
    response_class=HTMLResponse,
    summary="Render the Audit Timeline page",
)
def audit_page(request: Request) -> HTMLResponse:
    """Render the AI Action Audit Timeline page for browser clients."""
    return templates.TemplateResponse(
        request,
        "audit_timeline.html",
        {
            "active_page": "audit",
        },
    )




