"""Authentication routes: /login, /register, /logout with CSRF and PG rate limiting."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    create_session_token,
    generate_csrf_token,
    hash_password,
    verify_csrf_token,
    verify_password,
)
from app.core.templates import templates
from app.models import User
from app.services.rate_limit import (
    clear_login_attempts,
    is_login_rate_limited,
    record_failed_login,
)

router = APIRouter(tags=["auth"])


def _extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _set_csrf_cookie(response: Response, settings: Settings, csrf_token: str) -> None:
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=True,
        samesite="lax",
        secure=settings.effective_cookie_secure,
        max_age=7200,
    )


def _set_session_cookie(response: Response, settings: Settings, user: User) -> None:
    token = create_session_token(
        settings.secret_key,
        user_id=user.id,
        role=user.role,
        token_version=user.token_version,
    )
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.effective_cookie_secure,
        max_age=settings.session_max_age_seconds,
    )


def _render_auth_form(
    request: Request,
    settings: Settings,
    template_name: str,
    *,
    status_code: int = status.HTTP_200_OK,
    error: str | None = None,
) -> Response:
    csrf_token = generate_csrf_token(settings.secret_key)
    response = templates.TemplateResponse(
        request=request,
        name=template_name,
        context={"csrf_token": csrf_token, "error": error, "user": None},
        status_code=status_code,
    )
    _set_csrf_cookie(response, settings, csrf_token)
    return response


def _assert_csrf(request: Request, settings: Settings, csrf_token: str) -> None:
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    if not verify_csrf_token(
        settings.secret_key, cookie_token=cookie_token, form_token=csrf_token
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid CSRF token",
        )


@router.get("/login")
def login_form(
    request: Request, settings: Settings = Depends(get_settings)
) -> Response:
    """Render the login form with a fresh CSRF token."""
    return _render_auth_form(request, settings, "login.html")


@router.post("/login")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Authenticate user with CSRF validation and PostgreSQL rate limiting."""
    _assert_csrf(request, settings, csrf_token)

    normalized_email = email.strip().lower()
    client_ip = _extract_client_ip(request)

    if is_login_rate_limited(
        db,
        client_ip=client_ip,
        email=normalized_email,
        max_attempts=settings.login_rate_limit_max_attempts,
        window_seconds=settings.login_rate_limit_window_seconds,
    ):
        response = _render_auth_form(
            request,
            settings,
            "login.html",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            error="Prea multe încercări eșuate. Încearcă din nou mai târziu.",
        )
        response.headers["Retry-After"] = str(settings.login_rate_limit_window_seconds)
        return response

    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        record_failed_login(db, client_ip=client_ip, email=normalized_email)
        return _render_auth_form(
            request,
            settings,
            "login.html",
            status_code=status.HTTP_401_UNAUTHORIZED,
            error="Email sau parolă incorectă.",
        )

    clear_login_attempts(db, client_ip=client_ip, email=normalized_email)
    redirect = RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    _set_session_cookie(redirect, settings, user)
    return redirect


@router.get("/register")
def register_form(
    request: Request, settings: Settings = Depends(get_settings)
) -> Response:
    """Render the participant registration form with a fresh CSRF token."""
    return _render_auth_form(request, settings, "register.html")


@router.post("/register")
def register_submit(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Register a new participant account (never trusting client role)."""
    _assert_csrf(request, settings, csrf_token)

    normalized_email = email.strip().lower()
    cleaned_name = full_name.strip()

    if len(cleaned_name) < 2 or "@" not in normalized_email or len(password) < 8:
        return _render_auth_form(
            request,
            settings,
            "register.html",
            status_code=status.HTTP_400_BAD_REQUEST,
            error="Date invalide. Parola trebuie să aibă minim 8 caractere.",
        )

    existing = db.scalar(select(User.id).where(User.email == normalized_email))
    if existing is not None:
        return _render_auth_form(
            request,
            settings,
            "register.html",
            status_code=status.HTTP_409_CONFLICT,
            error="Există deja un cont cu acest email.",
        )

    user = User(
        email=normalized_email,
        full_name=cleaned_name,
        password_hash=hash_password(password),
        role="participant",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    redirect = RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    _set_session_cookie(redirect, settings, user)
    return redirect


@router.post("/logout")
def logout(
    request: Request,
    csrf_token: str = Form(...),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Clear the session cookie after validating CSRF."""
    _assert_csrf(request, settings, csrf_token)
    redirect = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    redirect.delete_cookie(key=SESSION_COOKIE_NAME)
    return redirect
