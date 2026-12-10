"""Shared Jinja2 templates instance with bani formatting filter."""

from __future__ import annotations

from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.services.money import format_bani

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
templates.env.filters["format_bani"] = format_bani
