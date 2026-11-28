"""Top-level API router: every feature router is mounted here under ``/api``.

Serving the API under ``/api`` (rather than at the root) lets one origin
serve both the React application (``/``) and the API (``/api/...``). This
avoids any CORS configuration and lets the session cookie be same-origin.
"""

from fastapi import APIRouter

from app.api.routes import health

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
