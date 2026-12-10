# CONTRACTS.md — API, RBAC, and Schema Contracts

Authoritative behavioral contracts for Project P46.

---

## C-001: Health Endpoint Contract
- **Endpoint**: `GET /health`
- **Auth**: Public (no authentication required).
- **Behavior**: Executes a live database check (`SELECT 1` via SQLAlchemy session).
- **Responses**:
  - `200 OK` (`application/json`): `{"status": "ok", "database": "ok"}` when PostgreSQL responds.
  - `503 Service Unavailable` (`application/json`): `{"status": "error", "database": "unavailable"}` when DB connectivity fails.

---

## C-002: Authentication & Protected Route Contract
- **Related**: `D-004`, `D-005`, `P-003`
- **Endpoints**:
  - `GET /login` -> `200 OK` HTML login page containing CSRF token.
  - `POST /login` -> Validates CSRF, checks PostgreSQL-backed rate limit (`429` if exceeded), verifies email + `bcrypt` password against `users.password_hash` and `users.is_active`:
    - Success: sets `HttpOnly`, `SameSite=Lax`, `Secure` (env-aware) session cookie; redirects `303 See Other` to `/dashboard` (or returns `200` if JSON client, depending on request).
    - Failure: returns `401 Unauthorized` with login error message.
  - `GET /register` -> `200 OK` HTML registration page containing CSRF token.
  - `POST /register` -> Validates CSRF, email uniqueness, password strength; creates user with `role = 'participant'`; sets session cookie and redirects `303` to `/dashboard` (returns `409 Conflict` or `400 Bad Request` on duplicate email / invalid input).
  - `POST /logout` -> Validates CSRF, clears session cookie, redirects `303` to `/login`.
- **Protected Routes**:
  - Examples for Milestone 1: `GET /dashboard`, `GET /me`, `GET /admin/users` (or `/campaigns/new`).
  - Unauthenticated access to any protected route MUST return **`401 Unauthorized`**.
  - Authenticated access without sufficient role MUST return **`403 Forbidden`**.

---

## C-003: Role-Based Access Control (RBAC) Matrix
- **Related**: `D-005`
- **Roles**:
  1. `participant`: Browse active campaigns, view volume tiers, place/cancel own orders, view own pickup status.
  2. `organizator`: Create/manage group-buy campaigns, define products and `price_tiers`, record `pickup_audits`.
  3. `furnizor`: View assigned/supplied campaigns and aggregated product quantities, confirm fulfillment/delivery milestones.
  4. `admin`: Full system access, user role management, audit visibility, campaign moderation.

---

## C-004: Core Relational Schema Invariants
- **Related**: `D-002`, `D-003`
- **Tables** (7 core domain tables + `login_attempts` in Milestone 1):
  1. `users`: `id`, `email` (unique, lowercase), `full_name`, `password_hash`, `role` (`participant`|`organizator`|`furnizor`|`admin`), `is_active`, `token_version`, `created_at`.
  2. `campaigns`: `id`, `organizer_id` (FK `users.id`), `supplier_id` (nullable FK `users.id`), `title`, `slug` (unique), `description`, `status` (`draft`|`open`|`threshold_met`|`closed`|`cancelled`), `min_threshold_bani` (`BIGINT >= 0`), `closes_at`, `created_at`.
  3. `products`: `id`, `campaign_id` (FK `campaigns.id`), `sku`, `name`, `unit_label`, `base_price_bani` (`BIGINT >= 0`), `stock_limit` (nullable `INT >= 0`), `reserved_qty` (`INT >= 0`, `<= stock_limit` when set), `created_at`.
  4. `price_tiers`: `id`, `product_id` (FK `products.id`), `min_qty` (`INT >= 1`), `unit_price_bani` (`BIGINT >= 0`), unique `(product_id, min_qty)`.
  5. `orders`: `id`, `campaign_id` (FK `campaigns.id`), `participant_id` (FK `users.id`), `status` (`pending`|`confirmed`|`cancelled`|`picked_up`), `total_bani` (`BIGINT >= 0`), `created_at`, `updated_at`.
  6. `order_items`: `id`, `order_id` (FK `orders.id`), `product_id` (FK `products.id`), `quantity` (`INT >= 1`), `locked_unit_price_bani` (`BIGINT >= 0`), unique `(order_id, product_id)`.
  7. `pickup_audits`: `id`, `order_id` (FK `orders.id`), `auditor_id` (FK `users.id`), `action` (`ready`|`picked_up`|`disputed`|`adjusted`), `notes`, `created_at`.
  8. `login_attempts`: `id`, `client_ip`, `email`, `attempted_at` (indexed `(client_ip, email, attempted_at)` for sliding-window rate limiting).
- **Invariants**:
  - All money columns end with `_bani` and use `BIGINT` (`>= 0`).
  - `order_items.quantity > 0` and `price_tiers.min_qty >= 1`.

---

## C-005: Smoke & CI Verification Contract
- **Related**: `D-007`
- **CI (`.github/workflows/ci.yml`)**:
  - Triggers on `push` and `pull_request`.
  - Runs a `postgres:16` service container.
  - Executes `alembic upgrade head`, `pytest`, and `python3 docs/agents/tools/ledger-lint.py`.
- **Smoke Script (`scripts/smoke.sh`)**:
  - Checks `GET /health` returns `200`.
  - Checks `GET /login` returns `200`.
  - Checks unauthenticated `GET /dashboard` (and `/me`) returns `401`.
  - Verifies login against seeded test accounts (and/or newly registered account) succeeds and accesses `/dashboard` with `200`.
