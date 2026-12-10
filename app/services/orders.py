"""Concurrency-safe order placement service using SELECT ... FOR UPDATE."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Campaign, Order, OrderItem, PriceTier, Product


class OrderError(Exception):
    """Base error for transactional order placement."""


class CampaignUnavailableError(OrderError):
    """Raised when a campaign is missing or not accepting orders."""


class InsufficientStockError(OrderError):
    """Raised when requested quantity exceeds product stock_limit."""


def _resolve_unit_price_bani(
    db: Session, product: Product, quantity: int
) -> int:
    """Determine applicable integer unit price in bani for the requested quantity."""
    tier = db.scalar(
        select(PriceTier)
        .where(PriceTier.product_id == product.id, PriceTier.min_qty <= quantity)
        .order_by(PriceTier.min_qty.desc())
        .limit(1)
    )
    return tier.unit_price_bani if tier is not None else product.base_price_bani


def place_order(
    db: Session,
    *,
    campaign_id: int,
    participant_id: int,
    items: list[tuple[int, int]],
) -> Order:
    """Place an order atomically, locking campaign then products in ID ascending order."""
    if not items:
        raise OrderError("Order must contain at least one item")

    # 1. Canonical lock order step 1: lock campaign row
    campaign = db.scalar(
        select(Campaign).where(Campaign.id == campaign_id).with_for_update()
    )
    if campaign is None or campaign.status not in ("open", "threshold_met"):
        raise CampaignUnavailableError("Campaign is not open for orders")

    # Aggregate quantities by product_id and lock products in ascending ID order
    qty_by_product: dict[int, int] = {}
    for product_id, qty in items:
        if qty < 1:
            raise OrderError("Quantity must be >= 1")
        qty_by_product[product_id] = qty_by_product.get(product_id, 0) + qty

    ordered_ids = sorted(qty_by_product.keys())
    locked_products = db.scalars(
        select(Product)
        .where(Product.id.in_(ordered_ids), Product.campaign_id == campaign_id)
        .order_by(Product.id.asc())
        .with_for_update()
    ).all()

    if len(locked_products) != len(ordered_ids):
        raise OrderError("One or more products do not belong to this campaign")

    order = Order(
        campaign_id=campaign_id,
        participant_id=participant_id,
        status="pending",
        total_bani=0,
    )
    db.add(order)
    db.flush()

    total_bani = 0
    for product in locked_products:
        req_qty = qty_by_product[product.id]
        if (
            product.stock_limit is not None
            and product.reserved_qty + req_qty > product.stock_limit
        ):
            raise InsufficientStockError(
                f"Insufficient stock for product {product.sku}"
            )

        unit_price_bani = _resolve_unit_price_bani(db, product, req_qty)
        product.reserved_qty += req_qty
        total_bani += unit_price_bani * req_qty

        db.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                quantity=req_qty,
                locked_unit_price_bani=unit_price_bani,
            )
        )

    order.total_bani = total_bani
    db.flush()
    return order
