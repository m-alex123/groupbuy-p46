# AGENTS.md — Repository Agent Guide (Project P46)

Welcome to **Project P46 — Comenzi colective (group buy) cu praguri și prețuri pe volum**.
This file is the authoritative instruction set for all coding agents working in this repository.

## 1. Project Overview & Stack
- **Domain**: Collective group-buy campaigns with volume-based pricing tiers, campaign thresholds, supplier/organizer workflows, and pickup audits.
- **Stack**: Python 3.12+, FastAPI, Jinja2 (SSR), SQLAlchemy 2.0 (`psycopg` v3), Alembic, PostgreSQL 16.
- **Runtime & Deployment**: Docker Compose (`web` + `db`) for local development; Railway-ready configuration (`Dockerfile`, `railway.toml`, `DATABASE_URL`) for HTTPS production deployment.

## 2. Mandatory Reading Order
Before proposing changes or writing application code, read:
1. [CONTEXT.md](CONTEXT.md) — Current milestone, active state, and commands.
2. [docs/agents/ARCHITECTURE.md](docs/agents/ARCHITECTURE.md) — System boundaries, schema, and runtime topology.
3. [docs/agents/DECISIONS.md](docs/agents/DECISIONS.md) — Accepted and proposed architectural decisions (`D-*`).
4. [docs/agents/PATTERNS.md](docs/agents/PATTERNS.md) — Coding conventions and concurrency/security patterns (`P-*`).
5. [docs/agents/CONTRACTS.md](docs/agents/CONTRACTS.md) — Endpoint, auth, RBAC, and DB contracts (`C-*`).
6. [docs/agents/OPEN-QUESTIONS.md](docs/agents/OPEN-QUESTIONS.md) — Unresolved design questions (`Q-*`).

## 3. Core Engineering Rules
1. **Integer Money Only**: All monetary values MUST be stored and calculated as integers in `bani` (1 RON = 100 bani). Never use `float` for prices, totals, or thresholds.
2. **Concurrency Safety**: Any mutation of campaign quantities, product stock/commitments, tier evaluations, or order statuses MUST acquire row locks via `SELECT ... FOR UPDATE` (`with_for_update()`) in the canonical lock order defined in [docs/agents/PATTERNS.md](docs/agents/PATTERNS.md).
3. **Security Defaults**:
   - Passwords hashed with `bcrypt`.
   - Session cookies must be `HttpOnly`, `SameSite=Lax`, and `Secure` (enabled whenever running over HTTPS / non-local environment).
   - State-changing HTML/form endpoints require CSRF validation.
   - `POST /login` must enforce rate limiting.
   - Unauthenticated requests to protected routes MUST return `401 Unauthorized` (see [docs/agents/CONTRACTS.md](docs/agents/CONTRACTS.md)).
4. **Migrations First**: Schema changes must have a corresponding Alembic migration; never modify tables ad-hoc.
5. **Ledger Discipline**:
   - Record non-trivial architectural choices in [docs/agents/DECISIONS.md](docs/agents/DECISIONS.md) (`D-NNN`).
   - Record reusable implementation conventions in [docs/agents/PATTERNS.md](docs/agents/PATTERNS.md) (`P-NNN`).
   - Update [docs/agents/CONTRACTS.md](docs/agents/CONTRACTS.md) (`C-NNN`) when endpoints, status codes, or RBAC rules change.
   - Update [CONTEXT.md](CONTEXT.md) at milestone or phase boundaries.

## 4. Verification Gates
Before considering any task complete, run:
```bash
python3 docs/agents/tools/ledger-lint.py
pytest
```
When changing HTTP routes, auth, or startup configuration, also verify against a running stack using:
```bash
./scripts/smoke.sh
```
