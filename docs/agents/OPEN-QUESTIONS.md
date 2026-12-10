# OPEN-QUESTIONS.md — Unresolved Questions & Assumptions

Track open product or technical decisions here. Resolve into [DECISIONS.md](DECISIONS.md) before locking behavior.
Statuses: `Open` | `Resolved` | `Deferred`

---

## Q-001: Volume Pricing Tier Semantics (Retroactive vs Marginal)
- **Status**: Resolved
- **Context**: In group-buy campaigns with `price_tiers`, when total campaign quantity for a product crosses a volume tier (e.g., 10+ units drops price from 2500 bani to 2100 bani), does the lower price apply retroactively to all existing orders in the campaign upon campaign lock/close, or only to new orders at the current tier?
- **Current Assumption**: Resolved (`D-003`): Milestone 1 models `price_tiers` and `order_items.locked_unit_price_bani`, deferring full retroactive tier recalculation and shortage allocation to Milestone 2.
- **Owner**: Product / User

---

## Q-002: Campaign Threshold Metric (Total Value in `bani` vs Total Units)
- **Status**: Resolved
- **Context**: Does a campaign's threshold (`prag`) measure total committed order value in `bani` (`min_threshold_bani`), total unit count per product, or both?
- **Current Assumption**: Resolved (`D-003`): Milestone 1 models `campaigns.min_threshold_bani` (MOQ) and `price_tiers.min_qty`, deferring full threshold & shortage allocation rules to Milestone 2.
- **Owner**: Product / User

---

## Q-003: Multi-Worker Rate Limiting Store Beyond Milestone 1
- **Status**: Resolved
- **Context**: `D-004` originally considered in-memory rate limiting for `POST /login` in Milestone 1, which does not persist across restarts or multiple workers.
- **Current Assumption**: Resolved (`D-004`): Store login rate-limit attempts directly in PostgreSQL (`login_attempts` table) from Milestone 1 onward.
- **Owner**: Engineering

---

## Q-004: Cloud Deployment Target & Configuration
- **Status**: Resolved
- **Context**: Should Milestone 1 target Render (`render.yaml`) or Railway (`railway.toml`) alongside `Dockerfile` and `docker-compose.yml`?
- **Current Assumption**: Resolved (`D-006`): Deploy on Railway using `railway.toml` (`alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`) and `Dockerfile`, keeping `docker-compose.yml` for local development.
- **Owner**: Product / User
