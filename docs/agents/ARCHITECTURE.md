# ARCHITECTURE.md — System Architecture Overview

## 1. High-Level Overview
Project P46 (**Comenzi colective cu praguri și prețuri pe volum**) is a server-rendered transactional web application built with **FastAPI**, **Jinja2**, **SQLAlchemy 2.0**, and **PostgreSQL 16**.

```
+--------------------+        HTTPS (Railway) / HTTP (Local)       +------------------------+
|  Browser / curl    | ------------------------------------------> |  FastAPI Web App       |
|  (SSR + Cookies)   | <------------------------------------------ |  (Uvicorn + Jinja2)    |
+--------------------+                                             +-----------+------------+
                                                                               |
                                                                   SQLAlchemy 2.0 (psycopg3)
                                                                   SELECT ... FOR UPDATE
                                                                               |
                                                                               v
                                                                   +------------------------+
                                                                   |  PostgreSQL 16         |
                                                                   |  Core Tables + Auth RL |
                                                                   +------------------------+
```

## 2. Application Layers
- **Presentation (`app/routers/`, `app/templates/`, `app/static/`)**:
  - FastAPI routers handle HTTP requests, CSRF verification, rate limiting, and session cookie extraction.
  - Jinja2 renders HTML pages (`login.html`, `register.html`, `dashboard.html`, etc.) with `bani`-to-RON formatting filters.
- **Security & Auth (`app/core/security.py`)**:
  - `bcrypt` password hashing.
  - Signed `HttpOnly` / `SameSite=Lax` / `Secure` (env-configured) cookies via `itsdangerous`.
  - Role guards for `participant`, `organizator`, `furnizor`, and `admin` (`401` unauthenticated, `403` unauthorized).
- **Domain Services (`app/services/`)**:
  - Encapsulates transactional business operations inside explicit DB transactions.
  - Uses canonical row-locking order (`campaigns` -> `products` -> `orders`) via `SELECT ... FOR UPDATE` (`P-002`).
- **Persistence (`app/models/`, `alembic/`)**:
  - 7 core tables (`users`, `campaigns`, `products`, `price_tiers`, `orders`, `order_items`, `pickup_audits`) with integer `bani` columns (`D-002`, `D-003`).
  - Versioned schema migrations managed by Alembic.

## 3. Core Entity Relationships
- `users (1) ---> (N) campaigns` (as `organizer_id` and optional `supplier_id`)
- `campaigns (1) ---> (N) products`
- `products (1) ---> (N) price_tiers`
- `campaigns (1) ---> (N) orders`
- `users (1) ---> (N) orders` (as `participant_id`)
- `orders (1) ---> (N) order_items` <--- `(1) products`
- `orders (1) ---> (N) pickup_audits` <--- `(1) users` (as `auditor_id`)

## 4. Runtime & Deployment Topology
- **Local Development**: `docker-compose.yml` starts `db` (`postgres:16-alpine` with healthcheck) and `web` (FastAPI on `:8000`), automatically running migrations and optional dev seed accounts (`scripts/seed.py`).
- **CI (`.github/workflows/ci.yml`)**: Spins up a `postgres:16` service container, executes `alembic upgrade head`, `pytest`, and `python3 docs/agents/tools/ledger-lint.py`.
- **Production (Railway)**: `railway.toml` + `Dockerfile` deploys the FastAPI web service running `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` with `COOKIE_SECURE=true`, `APP_ENV=production`, and managed PostgreSQL `DATABASE_URL` normalized to `postgresql+psycopg://`.
