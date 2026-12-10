"""Idempotent seed script for Milestone 1 development & smoke verification."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.db import get_session_factory  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import Campaign, PriceTier, Product, User  # noqa: E402

DEFAULT_TEST_PASSWORD = os.environ.get("SEED_DEFAULT_PASSWORD", "P46TestPass123!")

SEED_ACCOUNTS = [
    ("participant@p46.local", "Participant Demo", "participant"),
    ("organizator@p46.local", "Organizator Demo", "organizator"),
    ("furnizor@p46.local", "Furnizor Demo", "furnizor"),
    ("admin@p46.local", "Admin Demo", "admin"),
]


def seed() -> None:
    """Insert default 4-role test accounts and one sample campaign if absent."""
    SessionFactory = get_session_factory()
    with SessionFactory() as db:
        users_by_role: dict[str, User] = {}
        for email, full_name, role in SEED_ACCOUNTS:
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                user = User(
                    email=email,
                    full_name=full_name,
                    password_hash=hash_password(DEFAULT_TEST_PASSWORD),
                    role=role,
                    is_active=True,
                )
                db.add(user)
                db.flush()
            users_by_role[role] = user

        campaign = db.scalar(
            select(Campaign).where(Campaign.slug == "miere-poliflora-2026")
        )
        if campaign is None:
            campaign = Campaign(
                organizer_id=users_by_role["organizator"].id,
                supplier_id=users_by_role["furnizor"].id,
                title="Miere Poliflora de Munte 2026",
                slug="miere-poliflora-2026",
                description="Campanie demonstrativa cu prag minim si preturi pe volum.",
                status="open",
                min_threshold_bani=50000,
            )
            db.add(campaign)
            db.flush()

            product = Product(
                campaign_id=campaign.id,
                sku="MIERE-POLI-1KG",
                name="Borcan Miere Poliflora 1kg",
                unit_label="borcan",
                base_price_bani=3800,
                stock_limit=100,
                reserved_qty=0,
            )
            db.add(product)
            db.flush()

            db.add_all(
                [
                    PriceTier(product_id=product.id, min_qty=5, unit_price_bani=3400),
                    PriceTier(product_id=product.id, min_qty=10, unit_price_bani=3000),
                ]
            )

        db.commit()
    print("Seed completed successfully.")


if __name__ == "__main__":
    seed()
