"""FastAPI application factory and entrypoint."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.routers import auth, dashboard, health

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    settings.validate_for_startup()

    application = FastAPI(title="GroupBuy P46", version="0.1.0")
    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    application.include_router(health.router)
    application.include_router(auth.router)
    application.include_router(dashboard.router)
    return application


app = create_app()
