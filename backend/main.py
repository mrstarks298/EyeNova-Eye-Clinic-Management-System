"""Stable Uvicorn entry point; application setup lives in backend/app/main.py."""

from .app.main import app

__all__ = ["app"]
