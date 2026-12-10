# CONTEXT.md — Project P46 Current State

## Project Identity
- **Name**: GroupBuy P46 — *Comenzi colective (group buy) cu praguri și prețuri pe volum*
- **Repository**: `groupbuy-p46`
- **Current Phase**: Milestone 1 (Checkpoint) — Complete & Verified
- **Last Updated**: 2026-12-10

## Current Status
- Graffino Agentic Code Setup initialized (`AGENTS.md`, `CLAUDE.md`, `CONTEXT.md`, `docs/agents/*`, `docs/agents/tools/ledger-lint.py`).
- Decisions `D-001`–`D-007` accepted in [docs/agents/DECISIONS.md](docs/agents/DECISIONS.md) (Railway deployment via `railway.toml`, PostgreSQL-backed `login_attempts` rate limiting).
- Milestone 1 implemented and verified:
  - 8-table PostgreSQL 16 schema (`users`, `campaigns`, `products`, `price_tiers`, `orders`, `order_items`, `pickup_audits`, `login_attempts`) via Alembic (`0001_initial_schema`).
  - Integer `bani` currency helpers, `SELECT ... FOR UPDATE` canonical locking order, `bcrypt`, signed `HttpOnly`/`SameSite=Lax`/`Secure` cookies, CSRF protection, PostgreSQL-backed login rate limiting (`429`), and 4-role RBAC (`401` unauthenticated, `403` unauthorized).
  - Verified with `python3 docs/agents/tools/ledger-lint.py`, `pytest -v` (9 passed against PostgreSQL 16), and `./scripts/smoke.sh`.

## Milestone 1 (Checkpoint) Goals
1. `docker-compose.yml` running `web` (FastAPI) and `db` (PostgreSQL 16) locally.
2. Core relational schema (`users`, `campaigns`, `products`, `price_tiers`, `orders`, `order_items`, `pickup_audits`) with Alembic migrations, integer money in `bani`, and `SELECT ... FOR UPDATE` concurrency safety.
3. `/health` DB connectivity check, `/login` & `/register` (`bcrypt`, `HttpOnly`/`Secure`/`SameSite` cookies, CSRF, login rate limiting), and 4 RBAC roles (`participant`, `organizator`, `furnizor`, `admin`).
4. `.github/workflows/ci.yml` on `push` & `pull_request` with Postgres 16 service container, `pytest`, and `python3 docs/agents/tools/ledger-lint.py`.
5. `scripts/smoke.sh` verifying `/health`, `/login`, `401` on protected routes, and seeded/test accounts.

## Ledger Index
- [Architecture](docs/agents/ARCHITECTURE.md)
- [Decisions](docs/agents/DECISIONS.md)
- [Patterns](docs/agents/PATTERNS.md)
- [Contracts](docs/agents/CONTRACTS.md)
- [Open Questions](docs/agents/OPEN-QUESTIONS.md)
- [Ledger Linter](docs/agents/tools/ledger-lint.py)
