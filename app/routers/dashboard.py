"""Protected dashboard, identity, and role-gated RBAC endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.deps import get_current_user, require_roles
from app.core.security import CSRF_COOKIE_NAME, generate_csrf_token
from app.core.templates import templates
from app.models import Campaign, User

router = APIRouter(tags=["dashboard"])


@router.get("/")
def index(request: Request) -> Response:
    """Public landing page."""
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"user": None, "csrf_token": ""},
    )


@router.get("/dashboard")
def dashboard(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Authenticated SSR dashboard showing open campaigns."""
    campaigns = db.scalars(
        select(Campaign)
        .where(Campaign.status.in_(("open", "threshold_met")))
        .order_by(Campaign.created_at.desc())
    ).all()
    csrf_token = generate_csrf_token(settings.secret_key)
    response = templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "user": current_user,
            "campaigns": campaigns,
            "csrf_token": csrf_token,
        },
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=True,
        samesite="lax",
        secure=settings.effective_cookie_secure,
        max_age=7200,
    )
    return response


@router.get("/me")
def me(current_user: User = Depends(get_current_user)) -> dict[str, object]:
    """Return authenticated user profile as JSON."""
    return {
        "id": current_user.id,
        "email": current_user.email,
        "full_name": current_user.full_name,
        "role": current_user.role,
    }


@router.get("/participant/orders")
def participant_orders(
    current_user: User = Depends(require_roles("participant", "admin")),
) -> dict[str, str]:
    """Role-gated participant endpoint stub."""
    return {"section": "participant_orders", "role": current_user.role}


@router.get("/organizator/campaigns")
def organizator_campaigns(
    current_user: User = Depends(require_roles("organizator", "admin")),
) -> dict[str, str]:
    """Role-gated organizator endpoint stub."""
    return {"section": "organizator_campaigns", "role": current_user.role}


@router.get("/furnizor/fulfillment")
def furnizor_fulfillment(
    current_user: User = Depends(require_roles("furnizor", "admin")),
) -> dict[str, str]:
    """Role-gated furnizor endpoint stub."""
    return {"section": "furnizor_fulfillment", "role": current_user.role}


@router.get("/admin/users")
def admin_users(
    current_user: User = Depends(require_roles("admin")),
) -> dict[str, str]:
    """Role-gated admin endpoint stub."""
    return {"section": "admin_users", "role": current_user.role}
