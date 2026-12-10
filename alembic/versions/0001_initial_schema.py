"""Initial Milestone 1 schema (8 tables, integer bani, RBAC, login_attempts).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False, server_default="participant"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "role IN ('participant', 'organizator', 'furnizor', 'admin')",
            name="ck_users_role_valid",
        ),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "campaigns",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "organizer_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "supplier_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="draft"),
        sa.Column("min_threshold_bani", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'open', 'threshold_met', 'closed', 'cancelled')",
            name="ck_campaigns_status_valid",
        ),
        sa.CheckConstraint("min_threshold_bani >= 0", name="ck_campaigns_min_threshold_nonneg"),
        sa.UniqueConstraint("slug", name="uq_campaigns_slug"),
    )
    op.create_index("ix_campaigns_organizer_id", "campaigns", ["organizer_id"])
    op.create_index("ix_campaigns_supplier_id", "campaigns", ["supplier_id"])

    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("campaigns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("unit_label", sa.String(length=50), nullable=False, server_default="buc"),
        sa.Column("base_price_bani", sa.BigInteger(), nullable=False),
        sa.Column("stock_limit", sa.Integer(), nullable=True),
        sa.Column("reserved_qty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("campaign_id", "sku", name="uq_products_campaign_sku"),
        sa.CheckConstraint("base_price_bani >= 0", name="ck_products_base_price_nonneg"),
        sa.CheckConstraint(
            "stock_limit IS NULL OR stock_limit >= 0", name="ck_products_stock_limit_nonneg"
        ),
        sa.CheckConstraint(
            "reserved_qty >= 0 AND (stock_limit IS NULL OR reserved_qty <= stock_limit)",
            name="ck_products_reserved_within_stock",
        ),
    )
    op.create_index("ix_products_campaign_id", "products", ["campaign_id"])

    op.create_table(
        "price_tiers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "product_id",
            sa.Integer(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("min_qty", sa.Integer(), nullable=False),
        sa.Column("unit_price_bani", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("product_id", "min_qty", name="uq_price_tiers_product_min_qty"),
        sa.CheckConstraint("min_qty >= 1", name="ck_price_tiers_min_qty_pos"),
        sa.CheckConstraint("unit_price_bani >= 0", name="ck_price_tiers_unit_price_nonneg"),
    )
    op.create_index("ix_price_tiers_product_id", "price_tiers", ["product_id"])

    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "campaign_id",
            sa.Integer(),
            sa.ForeignKey("campaigns.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "participant_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("total_bani", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'picked_up')",
            name="ck_orders_status_valid",
        ),
        sa.CheckConstraint("total_bani >= 0", name="ck_orders_total_nonneg"),
    )
    op.create_index("ix_orders_campaign_id", "orders", ["campaign_id"])
    op.create_index("ix_orders_participant_id", "orders", ["participant_id"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "order_id",
            sa.Integer(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            sa.Integer(),
            sa.ForeignKey("products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("locked_unit_price_bani", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("order_id", "product_id", name="uq_order_items_order_product"),
        sa.CheckConstraint("quantity >= 1", name="ck_order_items_qty_pos"),
        sa.CheckConstraint(
            "locked_unit_price_bani >= 0", name="ck_order_items_unit_price_nonneg"
        ),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])
    op.create_index("ix_order_items_product_id", "order_items", ["product_id"])

    op.create_table(
        "pickup_audits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "order_id",
            sa.Integer(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "auditor_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "action IN ('ready', 'picked_up', 'disputed', 'adjusted')",
            name="ck_pickup_audits_action_valid",
        ),
    )
    op.create_index("ix_pickup_audits_order_id", "pickup_audits", ["order_id"])
    op.create_index("ix_pickup_audits_auditor_id", "pickup_audits", ["auditor_id"])

    op.create_table(
        "login_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("client_ip", sa.String(length=64), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column(
            "attempted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_login_attempts_ip_email_time",
        "login_attempts",
        ["client_ip", "email", "attempted_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_login_attempts_ip_email_time", table_name="login_attempts")
    op.drop_table("login_attempts")
    op.drop_index("ix_pickup_audits_auditor_id", table_name="pickup_audits")
    op.drop_index("ix_pickup_audits_order_id", table_name="pickup_audits")
    op.drop_table("pickup_audits")
    op.drop_index("ix_order_items_product_id", table_name="order_items")
    op.drop_index("ix_order_items_order_id", table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("ix_orders_participant_id", table_name="orders")
    op.drop_index("ix_orders_campaign_id", table_name="orders")
    op.drop_table("orders")
    op.drop_index("ix_price_tiers_product_id", table_name="price_tiers")
    op.drop_table("price_tiers")
    op.drop_index("ix_products_campaign_id", table_name="products")
    op.drop_table("products")
    op.drop_index("ix_campaigns_supplier_id", table_name="campaigns")
    op.drop_index("ix_campaigns_organizer_id", table_name="campaigns")
    op.drop_table("campaigns")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
