# DECISIONS.md — Architectural Decision Ledger

All architectural decisions for Project P46 are recorded here.
Statuses: `Proposed` | `Accepted` | `Superseded` | `Deprecated`

---

## D-001: Python + FastAPI + Jinja2 SSR + Sync SQLAlchemy 2.0 Stack
- **Status**: Accepted
- **Date**: 2026-12-10
- **Context**: Project P46 requires rapid delivery of a transactional web application with server-rendered HTML, relational PostgreSQL persistence, explicit row-level locking (`SELECT ... FOR UPDATE`), and straightforward local Docker + Railway deployment.
- **Decision**: Use Python 3.12 (container/CI baseline), FastAPI, Jinja2 templates for SSR, and synchronous SQLAlchemy 2.0 with `psycopg` v3 (`psycopg[binary]`) and Alembic for migrations.
- **Consequences**:
  - FastAPI executes sync route handlers in its AnyIO worker threadpool without blocking the event loop.
  - Synchronous SQLAlchemy 2.0 integrates seamlessly with Alembic, `pytest` fixtures, and explicit `with_for_update()` locking without async greenlet pitfalls.
  - Tradeoff: Lower raw connection concurrency per worker than pure `asyncpg`, mitigated by Uvicorn workers and bounded DB connection pooling.
- **Alternatives**: Async SQLAlchemy + `asyncpg` (higher complexity for Alembic/test fixtures); Django (heavier framework footprint when explicit FastAPI route contracts are desired).

---

## D-002: Integer Currency Representation in `bani`
- **Status**: Accepted
- **Date**: 2026-12-10
- **Context**: Volume pricing tiers, campaign minimum thresholds, and group-buy order totals must remain exact without IEEE-754 floating-point drift.
- **Decision**: Store and compute all monetary values strictly as 64-bit signed integers (`BIGINT`) representing `bani` (1 RON = 100 bani). Use integer arithmetic in all domain calculations and format to RON (`"12.50 RON"`) only in Jinja2/API presentation helpers.
- **Consequences**:
  - Zero floating-point rounding errors across price tiers, subtotals, and campaign revenue thresholds.
  - Database `CHECK` constraints enforce non-negative `bani` amounts (`>= 0`).
  - Tradeoff: Forms/inputs accepting decimal RON strings must parse via `Decimal` -> exact integer `bani` at the validation boundary (see [PATTERNS.md](PATTERNS.md) `P-001`).
- **Alternatives**: `NUMERIC(12, 2)` in Postgres + `Decimal` in Python (viable, but integer `bani` is simpler, faster, and enforces strict unit uniformity).

---

## D-003: Core Relational Schema & `SELECT ... FOR UPDATE` Locking Order
- **Status**: Accepted
- **Date**: 2026-12-10
- **Context**: Concurrent participants placing or cancelling orders can trigger race conditions on product stock limits, campaign minimum-threshold achievement, and volume tier transitions.
- **Decision**: Define 7 core business tables in PostgreSQL 16 (`users`, `campaigns`, `products`, `price_tiers`, `orders`, `order_items`, `pickup_audits`) plus `login_attempts` (per `D-004`), managed via Alembic. Enforce row-level pessimistic locking (`SELECT ... FOR UPDATE`) inside explicit SQLAlchemy transactions in a strict canonical lock order: `campaigns` -> `products` (ordered by `id ASC`) -> `orders` (ordered by `id ASC`). Milestone 1 models `price_tiers` and `min_threshold_bani` (MOQ), deferring full retroactive tier recalculation and shortage allocation to Milestone 2 (`Q-001`, `Q-002`).
- **Consequences**:
  - Eliminates lost updates, overselling, and tier-evaluation races under concurrent writes.
  - Canonical lock ordering prevents deadlocks across concurrent order transactions.
  - Tradeoff: Slightly higher lock contention on hot campaigns, acceptable for group-buy volume.
- **Alternatives**: Optimistic locking with version columns and retries (more retry boilerplate on hot campaign rows).

---

## D-004: Signed HttpOnly Session Cookies, CSRF Protection, and PostgreSQL Login Rate Limiting
- **Status**: Accepted
- **Date**: 2026-12-10
- **Context**: The application serves Jinja2 HTML forms and protected routes requiring browser-safe session management, password security, CSRF defense, and brute-force mitigation that survives server restarts and multi-worker deployments without requiring Redis.
- **Decision**:
  - Hash passwords with `bcrypt` directly (12 rounds default).
  - Issue HMAC-SHA256 signed session cookies (`itsdangerous.URLSafeTimedSerializer`) containing `user_id`, `role`, and `token_version` (verified against `users.token_version` and `users.is_active` on protected requests for immediate server-side revocation).
  - Cookie attributes: `HttpOnly=True`, `SameSite=Lax`, `Secure=True` when `COOKIE_SECURE=true` (enabled in HTTPS production, configurable `false` only for local HTTP dev).
  - Protect state-changing form `POST` routes with a signed/double-submit CSRF token validated server-side in constant time.
  - Persist login rate-limit attempts in PostgreSQL (`login_attempts` table, keyed by `(client_ip, email)` with `attempted_at` timestamp), enforcing a sliding-window limit on `POST /login` and returning HTTP `429 Too Many Requests` when exceeded (`Q-003`).
- **Consequences**:
  - Rate limits survive process restarts and work across multiple web workers with zero external cache infrastructure.
  - Browser forms and `curl`/smoke scripts can authenticate cleanly using cookies and CSRF tokens.
- **Alternatives**: In-memory rate-limiting counters (lost on restart, fails across multiple workers); Redis store (unnecessary extra service in Milestone 1).

---

## D-005: Four-Role RBAC & Explicit `401` Contract on Protected Routes
- **Status**: Accepted
- **Date**: 2026-12-10
- **Context**: Group-buy operations involve four distinct actors (`participant`, `organizator`, `furnizor`, `admin`), and Milestone 1 verification requires automated smoke checks asserting HTTP `401` on protected routes.
- **Decision**:
  - Enforce a 4-role enum/check constraint on `users.role`: `participant`, `organizator`, `furnizor`, `admin`.
  - Public registration (`POST /register`) only creates `participant` accounts (privileged roles are seeded or promoted by `admin`).
  - All protected routes return HTTP `401 Unauthorized` when the caller has no valid authenticated session (rather than silently returning `302` redirect to `/login`), and HTTP `403 Forbidden` when authenticated without the required role (see [CONTRACTS.md](CONTRACTS.md) `C-002`).
- **Consequences**:
  - Clear security boundary for SSR clients, API clients, and `scripts/smoke.sh` (`401` assertions work uniformly).
  - Prevents privilege escalation via self-registration.
- **Alternatives**: `302` redirect to `/login` for `text/html` requests (would break straightforward `401` smoke assertions unless negotiated via `Accept` header; explicit `401` satisfies both).

---

## D-006: Docker Compose Local Runtime & Railway Deployment Configuration
- **Status**: Accepted
- **Date**: 2026-12-10
- **Context**: Milestone 1 requires one-command local startup (`docker compose up`) with PostgreSQL 16 and Railway-ready HTTPS deployment configuration (`Q-004`).
- **Decision**:
  - Provide `Dockerfile` (Python 3.12-slim, non-root `appuser`), `docker-compose.yml` (`web` + `db` using `postgres:16-alpine` with `pg_isready` healthcheck and persistent volume), and minimal `railway.toml` running `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
  - Normalize `DATABASE_URL` at startup (`postgres://` or `postgresql://` -> `postgresql+psycopg://`) to handle Railway/managed Postgres connection strings automatically.
  - Expose `GET /health` executing `SELECT 1` against Postgres and returning `200 OK` (or `503` if DB is unreachable).
- **Consequences**:
  - Consistent environment parity between local Docker Compose, GitHub Actions CI, and Railway HTTPS production.
- **Alternatives**: `render.yaml` Blueprint (user selected Railway instead of Render); running local Postgres natively on host without Docker (inconsistent across developer machines).

---

## D-007: GitHub Actions CI & Smoke Verification Gate
- **Status**: Accepted
- **Date**: 2026-12-10
- **Context**: Every push and pull request must automatically validate database migrations, unit/integration tests against real PostgreSQL 16, and agent ledger integrity.
- **Decision**:
  - Configure `.github/workflows/ci.yml` triggered on `push` and `pull_request` with a `postgres:16` service container, running `alembic upgrade head`, `pytest`, and `python3 docs/agents/tools/ledger-lint.py`.
  - Provide `scripts/smoke.sh` targeting `BASE_URL` (default `http://127.0.0.1:8000`) to verify `GET /health` (`200`), `GET /login` (`200`), protected route unauthenticated access (`401`), and seeded/registered test account login flow.
- **Consequences**:
  - Real Postgres semantics (`SELECT ... FOR UPDATE`, `CHECK` constraints, foreign keys, `login_attempts`) are tested in CI rather than mocked with SQLite.
- **Alternatives**: SQLite in-memory tests (fails to catch Postgres locking, `BIGINT`, or constraint differences).
