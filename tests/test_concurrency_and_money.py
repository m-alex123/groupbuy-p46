from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.models import Campaign, Order, PickupAudit, PriceTier, Product, User
from app.services.money import format_bani, parse_ron_to_bani
from app.services.orders import InsufficientStockError, place_order


def test_integer_bani_parsing_and_formatting() -> None:
    assert parse_ron_to_bani("12.50") == 1250
    assert parse_ron_to_bani("0.05") == 5
    assert parse_ron_to_bani("100") == 10000
    assert format_bani(1250) == "12.50 RON"
    assert format_bani(5) == "0.05 RON"

    with pytest.raises(ValueError):
        parse_ron_to_bani("12.345")
    with pytest.raises(ValueError):
        parse_ron_to_bani("-1.00")


def test_concurrent_orders_respect_stock_limit_with_for_update(
    test_engine, db_session: Session
) -> None:
    organizer = User(
        email="org-conc@example.com",
        full_name="Organizer",
        password_hash=hash_password("Pass12345!"),
        role="organizator",
    )
    p1 = User(
        email="p1-conc@example.com",
        full_name="Participant 1",
        password_hash=hash_password("Pass12345!"),
        role="participant",
    )
    p2 = User(
        email="p2-conc@example.com",
        full_name="Participant 2",
        password_hash=hash_password("Pass12345!"),
        role="participant",
    )
    db_session.add_all([organizer, p1, p2])
    db_session.flush()

    campaign = Campaign(
        organizer_id=organizer.id,
        title="Miere de tei",
        slug="miere-de-tei",
        status="open",
        min_threshold_bani=10000,
    )
    db_session.add(campaign)
    db_session.flush()

    product = Product(
        campaign_id=campaign.id,
        sku="MIERE-1KG",
        name="Borcan Miere 1kg",
        unit_label="borcan",
        base_price_bani=3500,
        stock_limit=5,
        reserved_qty=0,
    )
    db_session.add(product)
    db_session.flush()

    tier = PriceTier(product_id=product.id, min_qty=3, unit_price_bani=3000)
    db_session.add(tier)
    db_session.commit()

    SessionFactory = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)

    def _attempt_order(participant_id: int) -> str:
        session = SessionFactory()
        try:
            order = place_order(
                session,
                campaign_id=campaign.id,
                participant_id=participant_id,
                items=[(product.id, 3)],
            )
            audit = PickupAudit(
                order_id=order.id,
                auditor_id=organizer.id,
                action="ready",
                notes="Initial check",
            )
            session.add(audit)
            session.commit()
            return f"ok:{order.total_bani}"
        except InsufficientStockError:
            session.rollback()
            return "insufficient_stock"
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_attempt_order, [p1.id, p2.id]))

    assert sorted(results) == ["insufficient_stock", "ok:9000"]

    db_session.expire_all()
    refreshed_product = db_session.get(Product, product.id)
    assert refreshed_product is not None
    assert refreshed_product.reserved_qty == 3
    assert db_session.query(Order).count() == 1
