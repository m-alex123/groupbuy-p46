# PATTERNS.md — Engineering Patterns & Conventions

Established coding and operational patterns for Project P46.

---

## P-001: Integer `bani` Currency Parsing & Formatting
- **Related**: `D-002`
- **Rule**: Never convert user-entered currency via `float`.
- **Implementation**:
  - Domain & DB layer: store `price_bani: int`, `total_bani: int`, `threshold_bani: int` (`BIGINT`).
  - Input parsing helper: `parse_ron_to_bani(raw: str) -> int` using `decimal.Decimal` with exact scale check (`<= 2` decimal places) multiplied by `100` and converted to `int`.
  - Display helper (Jinja2 filter): `format_bani(amount_bani: int) -> str` returning `f"{amount_bani // 100}.{amount_bani % 100:02d} RON"` (handling negative values safely if adjustments ever occur).

---

## P-002: Transactional Row Locking (`SELECT ... FOR UPDATE`)
- **Related**: `D-003`
- **Rule**: Every service function that mutates stock, order items, campaign aggregates, or pickup state MUST run inside a single DB transaction (`with session.begin():` or `try/commit/rollback`) and lock rows using `.with_for_update()`.
- **Canonical Lock Order** (to avoid deadlocks):
  1. `campaigns` row (`WHERE id = :campaign_id`)
  2. `products` rows (`WHERE id IN (...) ORDER BY id ASC`)
  3. `orders` rows (`WHERE id = :order_id`)
- **Anti-Pattern**: Reading `product.reserved_qty` or `campaign.current_total_bani` outside a `FOR UPDATE` lock and writing back later.

---

## P-003: Session Cookie, CSRF, and Rate-Limiting Dependencies
- **Related**: `D-004`, `D-005`
- **Implementation**:
  - Auth dependency `get_current_user`: reads signed session cookie, verifies signature & expiry via `itsdangerous`, loads `User` from DB, verifies `user.is_active` and `user.token_version == payload["tv"]`. Missing/invalid/expired cookie raises HTTP `401`.
  - Role dependency factory `require_roles(*allowed_roles)`: depends on `get_current_user`; raises HTTP `403` if `user.role not in allowed_roles`.
  - CSRF helper: `GET` forms render a signed or session-bound `csrf_token` hidden input (and set CSRF cookie if double-submit); `POST` handlers verify `csrf_token` in constant time (`hmac.compare_digest`) and return `403` on mismatch.
  - Rate limiter on `POST /login`: persists attempt timestamps in PostgreSQL (`login_attempts` table) keyed by `(client_ip, email)` within a rolling time window; deletes expired/successful attempts or enforces threshold returning `429 Too Many Requests` with `Retry-After` header.

---

## P-004: FastAPI + Jinja2 Layered Module Layout
- **Related**: `D-001`
- **Structure**:
  - `app/core/` — `config.py` (Pydantic settings + `DATABASE_URL` normalization), `security.py` (bcrypt, cookies, CSRF, rate limiter), `db.py` (SQLAlchemy engine/session).
  - `app/models/` — SQLAlchemy 2.0 ORM models (`Base`, `User`, `Campaign`, `Product`, `PriceTier`, `Order`, `OrderItem`, `PickupAudit`).
  - `app/services/` — Pure transactional business logic (concurrency-safe order/campaign services, auth/user services).
  - `app/routers/` — Thin FastAPI HTTP routers (`health.py`, `auth.py`, `dashboard.py`, etc.) returning Jinja2 `TemplateResponse` or JSON.
  - `app/templates/` & `app/static/` — Jinja2 SSR templates and minimal CSS.

---

## P-005: Config & Seed Isolation for Tests and CI
- **Related**: `D-006`, `D-007`
- **Rule**: Never hardcode production secrets or rely on `.env` files in CI.
- **Implementation**:
  - All runtime configuration comes from environment variables with safe defaults for local dev only when `APP_ENV=development`.
  - Production (`APP_ENV=production`) fails fast on startup if `SECRET_KEY` is missing or weak.
  - Test fixtures use a dedicated PostgreSQL database (`DATABASE_URL` pointing to Postgres 16 in CI / local test DB), running Alembic migrations once per session and isolating each test via clean truncation or nested transaction rollback.
