"""Password hashing, signed session cookies, and CSRF utilities."""

from __future__ import annotations

import hmac
import secrets
from typing import Any

import bcrypt
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

SESSION_COOKIE_NAME = "p46_session"
CSRF_COOKIE_NAME = "p46_csrf"


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    if not password:
        raise ValueError("Password cannot be empty")
    hashed = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def _session_serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key, salt="p46-session")


def _csrf_serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key, salt="p46-csrf")


def create_session_token(
    secret_key: str, *, user_id: int, role: str, token_version: int
) -> str:
    """Sign a session payload containing user identity and revocation version."""
    payload = {"uid": user_id, "role": role, "tv": token_version}
    return _session_serializer(secret_key).dumps(payload)


def verify_session_token(
    secret_key: str, token: str, *, max_age_seconds: int
) -> dict[str, Any] | None:
    """Validate and decode a signed session token, returning None if invalid."""
    try:
        data = _session_serializer(secret_key).loads(token, max_age=max_age_seconds)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(data, dict) or "uid" not in data or "tv" not in data:
        return None
    return data


def generate_csrf_token(secret_key: str) -> str:
    """Create a signed CSRF token bound to a random nonce."""
    nonce = secrets.token_urlsafe(24)
    return _csrf_serializer(secret_key).dumps({"n": nonce})


def verify_csrf_token(
    secret_key: str,
    *,
    cookie_token: str | None,
    form_token: str | None,
    max_age_seconds: int = 7200,
) -> bool:
    """Verify double-submit CSRF cookie and form field match and hold valid signature."""
    if not cookie_token or not form_token:
        return False
    if not hmac.compare_digest(cookie_token, form_token):
        return False
    try:
        _csrf_serializer(secret_key).loads(form_token, max_age=max_age_seconds)
        return True
    except (BadSignature, SignatureExpired):
        return False
