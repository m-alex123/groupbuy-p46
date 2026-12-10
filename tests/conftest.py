from __future__ import annotations

import os
from collections.abc import Generator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings, normalize_database_url
from app.core.db import get_db
from app.main import create_app


def _get_test_database_url() -> str:
    raw = os.environ.get("TEST_DATABASE_URL") or os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:postgres@localhost:5432/groupbuy_p46",
    )
    return normalize_database_url(raw)


@pytest.fixture(scope="session")
def test_engine():
    db_url = _get_test_database_url()
    os.environ["DATABASE_URL"] = db_url
    get_settings.cache_clear()

    engine = create_engine(db_url, pool_pre_ping=True)
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(test_engine) -> Generator[None, None, None]:
    """Truncate all application tables before each test for deterministic isolation."""
    with test_engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE "
                "pickup_audits, order_items, orders, price_tiers, products, "
                "campaigns, login_attempts, users "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest.fixture()
def db_session(test_engine) -> Generator[Session, None, None]:
    SessionFactory = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    session = SessionFactory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(test_engine) -> Generator[TestClient, None, None]:
    SessionFactory = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
