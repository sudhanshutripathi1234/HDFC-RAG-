"""Railway / Railpack entrypoint — exposes FastAPI app as ``main:app``."""

from src.api.app import app

__all__ = ["app"]
