from __future__ import annotations

import re

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import LoginAttempt, User

CSRF_RE = re.compile(r'name="csrf_token"\s+value="([^"]+)"')


def _extract_csrf(html: str) -> str:
    match = CSRF_RE.search(html)
    assert match is not None, "Expected csrf_token hidden field in HTML form"
    return match.group(1)


def _create_user(db: Session, email: str, password: str, role: str) -> User:
    user = User(
        email=email.lower(),
        full_name=f"Test {role.title()}",
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _login(client: TestClient, email: str, password: str):
    login_page = client.get("/login")
    assert login_page.status_code == 200
    csrf_token = _extract_csrf(login_page.text)
    return client.post(
        "/login",
        data={"email": email, "password": password, "csrf_token": csrf_token},
        follow_redirects=False,
    )


def test_protected_routes_return_401_when_unauthenticated(client: TestClient) -> None:
    for path in (
        "/dashboard",
        "/me",
        "/participant/orders",
        "/organizator/campaigns",
        "/furnizor/fulfillment",
        "/admin/users",
    ):
        resp = client.get(path, follow_redirects=False)
        assert resp.status_code == 401, f"Expected 401 on {path}, got {resp.status_code}"


def test_register_creates_participant_and_sets_secure_cookie_flags(
    client: TestClient, db_session: Session
) -> None:
    reg_page = client.get("/register")
    assert reg_page.status_code == 200
    csrf_token = _extract_csrf(reg_page.text)

    resp = client.post(
        "/register",
        data={
            "email": "Ana.Popescu@Example.com",
            "full_name": "Ana Popescu",
            "password": "StrongPassword123!",
            "role": "admin",  # Attempted privilege escalation must be ignored
            "csrf_token": csrf_token,
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/dashboard"

    set_cookie = resp.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie or "httponly" in set_cookie.lower()
    assert "samesite=lax" in set_cookie.lower()

    user = db_session.scalar(select(User).where(User.email == "ana.popescu@example.com"))
    assert user is not None
    assert user.role == "participant"
    assert user.password_hash.startswith("$2")

    me_resp = client.get("/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["role"] == "participant"


def test_csrf_is_enforced_on_login_and_logout(client: TestClient, db_session: Session) -> None:
    _create_user(db_session, "csrf@example.com", "SecretPass123!", "participant")

    bad_login = client.post(
        "/login",
        data={"email": "csrf@example.com", "password": "SecretPass123!", "csrf_token": "invalid"},
        follow_redirects=False,
    )
    assert bad_login.status_code == 403

    ok_login = _login(client, "csrf@example.com", "SecretPass123!")
    assert ok_login.status_code == 303

    bad_logout = client.post("/logout", data={"csrf_token": "wrong"}, follow_redirects=False)
    assert bad_logout.status_code == 403


def test_login_rate_limiting_persists_in_postgres_and_returns_429(
    client: TestClient, db_session: Session
) -> None:
    _create_user(db_session, "ratelimit@example.com", "CorrectPass123!", "participant")

    for attempt in range(5):
        resp = _login(client, "ratelimit@example.com", f"WrongPass{attempt}")
        assert resp.status_code == 401

    attempts_in_db = db_session.scalars(
        select(LoginAttempt).where(LoginAttempt.email == "ratelimit@example.com")
    ).all()
    assert len(attempts_in_db) == 5

    blocked = _login(client, "ratelimit@example.com", "CorrectPass123!")
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_rbac_role_matrix_across_all_four_roles(
    client: TestClient, db_session: Session
) -> None:
    accounts = {
        "participant": ("part@example.com", "Pass12345!"),
        "organizator": ("org@example.com", "Pass12345!"),
        "furnizor": ("furn@example.com", "Pass12345!"),
        "admin": ("admin@example.com", "Pass12345!"),
    }
    for role, (email, pwd) in accounts.items():
        _create_user(db_session, email, pwd, role)

    expectations = {
        "participant": {
            "/dashboard": 200,
            "/participant/orders": 200,
            "/organizator/campaigns": 403,
            "/furnizor/fulfillment": 403,
            "/admin/users": 403,
        },
        "organizator": {
            "/dashboard": 200,
            "/participant/orders": 403,
            "/organizator/campaigns": 200,
            "/furnizor/fulfillment": 403,
            "/admin/users": 403,
        },
        "furnizor": {
            "/dashboard": 200,
            "/participant/orders": 403,
            "/organizator/campaigns": 403,
            "/furnizor/fulfillment": 200,
            "/admin/users": 403,
        },
        "admin": {
            "/dashboard": 200,
            "/participant/orders": 200,
            "/organizator/campaigns": 200,
            "/furnizor/fulfillment": 200,
            "/admin/users": 200,
        },
    }

    for role, routes in expectations.items():
        email, pwd = accounts[role]
        client.cookies.clear()
        login_resp = _login(client, email, pwd)
        assert login_resp.status_code == 303
        for path, expected_status in routes.items():
            resp = client.get(path, follow_redirects=False)
            assert resp.status_code == expected_status, (
                f"Role {role} on {path}: expected {expected_status}, got {resp.status_code}"
            )
