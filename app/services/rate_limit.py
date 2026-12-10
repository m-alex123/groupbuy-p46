"""PostgreSQL-backed login rate-limiting service."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import LoginAttempt


def is_login_rate_limited(
    db: Session,
    *,
    client_ip: str,
    email: str,
    max_attempts: int,
    window_seconds: int,
) -> bool:
    """Return True if (client_ip, email) reached max_attempts within the window."""
    cutoff = datetime.now(UTC) - timedelta(seconds=window_seconds)
    count = db.scalar(
        select(func.count(LoginAttempt.id)).where(
            LoginAttempt.client_ip == client_ip,
            LoginAttempt.email == email,
            LoginAttempt.attempted_at >= cutoff,
        )
    )
    return (count or 0) >= max_attempts


def record_failed_login(db: Session, *, client_ip: str, email: str) -> None:
    """Persist a failed login attempt in PostgreSQL."""
    db.add(LoginAttempt(client_ip=client_ip, email=email))
    db.commit()


def clear_login_attempts(db: Session, *, client_ip: str, email: str) -> None:
    """Clear stored login attempts for (client_ip, email) after a valid login."""
    db.execute(
        delete(LoginAttempt).where(
            LoginAttempt.client_ip == client_ip,
            LoginAttempt.email == email,
        )
    )
    db.commit()
