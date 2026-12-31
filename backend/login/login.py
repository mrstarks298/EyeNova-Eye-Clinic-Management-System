"""Compatibility entry point for the existing `uvicorn login:app --app-dir backend/login`."""

import sys
from pathlib import Path

# The legacy --app-dir can be used even when launched outside the project root.
project_root = str(Path(__file__).resolve().parents[2])
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from backend.main import app

__all__ = ["app"]
