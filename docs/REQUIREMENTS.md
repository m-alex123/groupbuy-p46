# REQUIREMENTS.md — Project P46 Specification & Traceability Matrix

**Project**: GroupBuy P46 — *Comenzi colective (group buy) cu praguri și prețuri pe volum*  
**Reference Ledgers**: [DECISIONS.md](agents/DECISIONS.md), [PATTERNS.md](agents/PATTERNS.md), [CONTRACTS.md](agents/CONTRACTS.md)

---

## 1. Functional Requirements (FR)

| ID | Requirement | Acceptance Criteria (Given / When / Then) | Status | Implemented / Planned Tests |
| :--- | :--- | :--- | :--- | :--- |
| **FR-01** | **Account Registration & 4-Role RBAC** (`D-005`, `C-003`) | Given a visitor on `/register`, when they submit valid `full_name`, `email`, and `password` (>= 8 chars) with a valid CSRF token, then a `participant` user is created (any client-supplied `role` is ignored), password is stored as a `bcrypt` hash, and a signed session cookie is issued. Privileged roles (`organizator`, `furnizor`, `admin`) require seeding or admin assignment. | Milestone 1 (Implemented) | `test_register_creates_participant_and_sets_secure_cookie_flags`, `test_rbac_role_matrix_across_all_four_roles` |
| **FR-02** | **Session Lifecycle & Profile** (`D-004`, `C-002`) | Given valid credentials + CSRF token on `POST /login`, then `p46_session` cookie is set (`HttpOnly`, `SameSite=Lax`, `Secure` in prod) and `GET /me` returns the active user profile. `POST /logout` with valid CSRF clears the session cookie. | Milestone 1 (Implemented) | `test_csrf_is_enforced_on_login_and_logout`, `test_protected_routes_return_401_when_unauthenticated` |
| **FR-03** | **Campaign Creation & Minimum Threshold (MOQ)** (`D-003`, `C-004`) | Given an `organizator` (or `admin`), when creating a campaign with `min_threshold_bani >= 0`, `slug`, and `closes_at`, then it persists in `draft` or `open` state; when active committed order totals reach `min_threshold_bani`, campaign status transitions to `threshold_met`. | Schema M1 / Workflow M2 | `test_campaign_lifecycle_transitions`, `test_campaign_threshold_met_on_order_commit` |
| **FR-04** | **Product Catalog & Volume Price Tiers** (`D-002`, `C-004`) | Given a campaign product with `base_price_bani` and optional `stock_limit`, an `organizator` can attach ordered `price_tiers` (`min_qty >= 1`, `unit_price_bani >= 0`, unique `(product_id, min_qty)`). | Schema M1 / UI M2 | `test_price_tier_uniqueness_and_validation`, `test_tier_lookup_for_quantity` |
| **FR-05** | **Order Placement & Stock Reservation** (`D-003`, `P-002`) | Given an `open` or `threshold_met` campaign, when a `participant` places an order for positive quantities within `stock_limit`, then `products.reserved_qty` increases atomically under `SELECT ... FOR UPDATE` and `orders.total_bani` equals the sum of `quantity * locked_unit_price_bani`. | Service M1 / UI M2 | `test_concurrent_orders_respect_stock_limit_with_for_update`, `test_order_cancellation_releases_stock` |
| **FR-06** | **Supplier Fulfillment Summary** (`C-003`) | Given a campaign assigned to a `furnizor`, when viewing `/furnizor/fulfillment`, then only assigned campaigns and aggregated product quantities (`SUM(order_items.quantity)`) are visible, and the supplier can record delivered quantities per product. | Stub M1 / Full M2 | `test_furnizor_sees_only_assigned_campaigns`, `test_furnizor_records_delivered_quantities` |
| **FR-07** | **Pickup Audits & Discrepancy Log** (`C-003`, `C-004`) | Given a closed/delivered campaign, an `organizator` or `admin` records `pickup_audits` (`ready`, `picked_up`, `disputed`, `adjusted`) with immutable timestamps and auditor ID; `picked_up` transitions `orders.status` atomically. | Schema M1 / Workflow M2 | `test_pickup_audit_records_immutable_trail`, `test_pickup_audit_updates_order_status` |

---

## 2. Core Twist Invariants (TW)

### TW-01: Retroactive Volume-Tier Pricing
- **Invariant Statement**: For any product `P` in an active campaign, let `Q_total` be the total committed quantity across all non-cancelled orders in that campaign. The effective campaign unit price `U(P, Q_total)` MUST equal the `unit_price_bani` of the `PriceTier` with the largest `min_qty <= Q_total` (or `P.base_price_bani` if no tier qualifies). Whenever `Q_total` changes (new order, order edit, order cancellation) or the campaign locks/closes, **all** active `OrderItem`s for `P` in that campaign MUST be updated retroactively to `locked_unit_price_bani = U(P, Q_total)` and each affected `Order.total_bani` recomputed in integer `bani` inside a single `SELECT ... FOR UPDATE` transaction (`campaigns -> products -> orders`).
- **Acceptance Criteria**:
  1. Given `base_price_bani = 3800` and tier `(min_qty=5, unit_price_bani=3400)`:
     - When Participant A orders `3` units (`Q_total = 3`), A's item locks at `3800` (`total_bani = 11400`).
     - When Participant B later orders `2` units (`Q_total = 5`), **both** A's and B's `locked_unit_price_bani` update retroactively to `3400` (`A.total_bani = 10200`, `B.total_bani = 6800`).
  2. When Participant B cancels before campaign close (`Q_total` drops back to `3`), A's item reverts retroactively to `3800` (`A.total_bani = 11400`).
  3. After `campaigns.status` becomes `closed`, tier prices are frozen and cannot mutate retroactively.
- **Planned Tests (Milestone 2)**:
  - `test_retroactive_tier_upgrade_recalculates_prior_orders`
  - `test_retroactive_tier_downgrade_on_order_cancellation`
  - `test_retroactive_repricing_is_atomic_under_concurrent_orders`

### TW-02: Exact-to-the-Ban Shortage Allocation & Deterministic Rounding
- **Invariant Statement**: When supplier delivery for product `P` delivers `D` units (`0 <= D < Q_total`) or applies an exact integer adjustment/refund `R_bani`:
  1. **Unit Allocation Conservation**: Allocated quantities `a_i` across active orders `i = 1..n` (ordered deterministically by `(orders.created_at ASC, orders.id ASC)`) MUST satisfy:
     - `0 <= a_i <= q_i` (no order receives more than it ordered),
     - `sum(a_i) == D` (zero units lost or fabricated),
     - Proportional Hamilton (largest-remainder) allocation: base `floor(D * q_i / Q_total)` using integer floor division `(D * q_i) // Q_total`, with remaining `D - sum(floor_i)` units assigned `+1` each to orders sorted by largest remainder `(D * q_i) % Q_total DESC`, tie-breaking by `(created_at ASC, order_id ASC)`.
  2. **Monetary Exact-to-the-Ban Conservation**: Every order's adjusted `total_bani` equals `sum(a_i * locked_unit_price_bani)` in exact integer `bani`. Any campaign-level split fee/discount `F_bani` divided across `n` orders allocates `F_bani // n` base `bani` plus `+1 ban` to the first `F_bani % n` orders in `(created_at ASC, order_id ASC)` order, guaranteeing `sum(split_i) == F_bani` to the exact `ban` with zero `float` arithmetic.
- **Acceptance Criteria**:
  1. Given 3 orders of `[2, 2, 2]` units (`Q_total = 6`) and supplier delivers `D = 4`: allocated units are `[2, 1, 1]` (or `[1, 2, 1]`/`[2, 1, 1]` strictly deterministic by `created_at ASC, order_id ASC`), `sum(a_i) == 4`, and order totals equal `a_i * locked_unit_price_bani`.
  2. Given `F_bani = 100` bani split across `3` equal orders: allocations are `[34, 33, 33]` bani, `sum == 100` bani, `0` drift.
  3. Given `D = 0` (complete supplier shortage): all orders receive `a_i = 0`, `total_bani = 0`.
- **Planned Tests (Milestone 2)**:
  - `test_shortage_allocation_conserves_exact_delivered_units`
  - `test_shortage_allocation_deterministic_tie_breaking`
  - `test_split_fee_conserves_exact_bani_without_float_drift`
  - `test_zero_delivery_shortage_allocates_zero_across_all_orders`

---

## 3. Non-Functional & Security Requirements (NFR)

| ID | Requirement | Acceptance Criteria | Status | Implemented / Planned Tests |
| :--- | :--- | :--- | :--- | :--- |
| **NFR-01** | **Integer Money Only** (`D-002`, `P-001`) | Zero `float` columns or calculations; invalid RON strings (>2 decimals, negative, empty) raise `ValueError`; DB `CHECK` constraints enforce `_bani >= 0`. | Milestone 1 (Implemented) | `test_integer_bani_parsing_and_formatting` |
| **NFR-02** | **Concurrency & Deadlock Freedom** (`D-003`, `P-002`) | Concurrent writes lock `campaigns -> products (id ASC) -> orders (id ASC)` via `SELECT ... FOR UPDATE`; stock cannot be oversold under parallel threads. | Milestone 1 (Implemented) | `test_concurrent_orders_respect_stock_limit_with_for_update` |
| **NFR-03** | **Password & Cookie Security** (`D-004`, `P-003`) | Passwords hashed with `bcrypt` (`$2b$`); session cookies set `HttpOnly`, `SameSite=Lax`, and `Secure` in production; `token_version` allows instant invalidation. | Milestone 1 (Implemented) | `test_register_creates_participant_and_sets_secure_cookie_flags` |
| **NFR-04** | **CSRF Protection** (`D-004`, `P-003`) | State-changing `POST` forms without matching signed double-submit CSRF token return `403 Forbidden`. | Milestone 1 (Implemented) | `test_csrf_is_enforced_on_login_and_logout` |
| **NFR-05** | **Persistent PostgreSQL Login Rate Limiting** (`D-004`, `P-003`) | Failed attempts on `POST /login` persist in `login_attempts` table; exceeding `LOGIN_RATE_LIMIT_MAX_ATTEMPTS` in window returns `429 Too Many Requests` with `Retry-After`. | Milestone 1 (Implemented) | `test_login_rate_limiting_persists_in_postgres_and_returns_429` |
| **NFR-06** | **Explicit `401` / `403` Auth Contract** (`D-005`, `C-002`) | Unauthenticated requests to protected routes return `401 Unauthorized`; insufficient role returns `403 Forbidden`. | Milestone 1 (Implemented) | `test_protected_routes_return_401_when_unauthenticated`, `test_rbac_role_matrix_across_all_four_roles` |
| **NFR-07** | **Healthcheck, CI & Smoke Gate** (`D-006`, `D-007`, `C-001`, `C-005`) | `GET /health` executes `SELECT 1` (`200` / `503`); CI runs `ledger-lint.py`, `alembic upgrade head`, and `pytest` against Postgres 16; `scripts/smoke.sh` verifies live stack. | Milestone 1 (Implemented) | `test_health_returns_200_when_db_connected`, `test_health_returns_503_when_db_unavailable` |
