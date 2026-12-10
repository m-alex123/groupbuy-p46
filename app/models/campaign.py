"""Campaign, Product, and PriceTier ORM models."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Campaign(Base):
    """Group-buy campaign with minimum threshold in bani."""

    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'open', 'threshold_met', 'closed', 'cancelled')",
            name="ck_campaigns_status_valid",
        ),
        CheckConstraint("min_threshold_bani >= 0", name="ck_campaigns_min_threshold_nonneg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organizer_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    supplier_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft")
    min_threshold_bani: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    closes_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    products: Mapped[list[Product]] = relationship(
        back_populates="campaign", cascade="all, delete-orphan"
    )


class Product(Base):
    """Product offered inside a campaign with integer base price in bani."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("campaign_id", "sku", name="uq_products_campaign_sku"),
        CheckConstraint("base_price_bani >= 0", name="ck_products_base_price_nonneg"),
        CheckConstraint(
            "stock_limit IS NULL OR stock_limit >= 0", name="ck_products_stock_limit_nonneg"
        ),
        CheckConstraint(
            "reserved_qty >= 0 AND (stock_limit IS NULL OR reserved_qty <= stock_limit)",
            name="ck_products_reserved_within_stock",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campaign_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_label: Mapped[str] = mapped_column(String(50), nullable=False, default="buc")
    base_price_bani: Mapped[int] = mapped_column(BigInteger, nullable=False)
    stock_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reserved_qty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    campaign: Mapped[Campaign] = relationship(back_populates="products")
    price_tiers: Mapped[list[PriceTier]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        order_by="PriceTier.min_qty.asc()",
    )


class PriceTier(Base):
    """Volume-based unit price tier in bani for a product."""

    __tablename__ = "price_tiers"
    __table_args__ = (
        UniqueConstraint("product_id", "min_qty", name="uq_price_tiers_product_min_qty"),
        CheckConstraint("min_qty >= 1", name="ck_price_tiers_min_qty_pos"),
        CheckConstraint("unit_price_bani >= 0", name="ck_price_tiers_unit_price_nonneg"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    min_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_bani: Mapped[int] = mapped_column(BigInteger, nullable=False)

    product: Mapped[Product] = relationship(back_populates="price_tiers")
